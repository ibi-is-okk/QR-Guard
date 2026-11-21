from contextlib import asynccontextmanager
import logging
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from qrguard_ml import get_model_status, predict_url
from .config import get_settings
from .payloads import identify_payload, normalize_url
from .resolver import resolve_url, UnsafeDestination
from .intel import check_openphish, check_urlhaus, check_google_safe_browsing
from .risk import assess_risk

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("qrguard")


class ModelSelection(BaseModel):
    random_forest: bool = True
    xgboost: bool = True
    distilbert: bool = True


class ScanRequest(BaseModel):
    payload: str = Field(min_length=1, max_length=8192)
    models: ModelSelection = Field(default_factory=ModelSelection)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield


app = FastAPI(
    title="QRGuard API", version="1.1.0",
    description="QR payload analysis with selectable local URL classifiers",
    lifespan=lifespan,
)
settings = get_settings()
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health")
async def health():
    model_status = get_model_status()
    return {
        "status": "ok",
        "service": "qrguard-api",
        "ml": "available" if any(item.get("available") for item in model_status.values()) else "unavailable",
        "models": model_status,
    }


@app.get("/api/providers")
async def providers():
    return {
        "openphish": {"configured": bool(settings.openphish_feed_url)},
        "urlhaus": {"configured": bool(settings.urlhaus_auth_key)},
        "google_safe_browsing": {"configured": bool(settings.google_safe_browsing_api_key)},
        "ml": {"configured": any(item.get("available") for item in get_model_status().values()), "models": get_model_status()},
    }


@app.post("/api/scan")
async def scan(request: ScanRequest):
    payload = request.payload.strip()
    if not payload:
        raise HTTPException(status_code=422, detail="Payload cannot be empty.")
    scan_id = str(uuid4())
    selected_models = request.models.model_dump()
    try:
        identified = identify_payload(payload)
        kind = identified["payload_type"]
        base = {
            "ok": True, "scan_id": scan_id, "payload_type": kind,
            "display_value": identified["display_value"], "original_url": None,
            "resolved_url": None, "redirect_chain": [], "verdict": "not_applicable",
            "risk_score": None, "reasons": [], "threat_intelligence": None,
            "ml": None, "analysis": {},
        }
        if kind in {"wifi", "contact"}:
            base["details"] = identified.get("details", {})
            base["reasons"] = ["This QR payload is identified and displayed locally. It is not sent to URL phishing classification."]
            return base
        if kind == "unsupported":
            base["reasons"] = ["This QR payload is not a supported URL, Wi-Fi or contact format."]
            return base

        original = normalize_url(identified["display_value"])
        base["original_url"] = original
        try:
            resolution = await resolve_url(original)
        except UnsafeDestination as exc:
            resolution = {"resolved_url": None, "redirect_chain": [original], "status": "blocked", "detail": str(exc)}

        analysis_url = resolution.get("resolved_url") or original
        # Never query external services or run local classifiers for SSRF-blocked destinations.
        if resolution.get("status") == "blocked":
            intel = {
                name: {"status": "unavailable", "match": None, "detail": "Skipped because the destination was blocked by URL safety policy."}
                for name in ("openphish", "urlhaus", "google_safe_browsing")
            }
            ml = {
                "status": "disabled" if not any(selected_models.values()) else "unavailable",
                "prediction": None, "score": None, "model": None,
                "requested_models": selected_models,
                "enabled_models": [name for name, enabled in selected_models.items() if enabled],
                "models": {},
            }
        else:
            import asyncio
            openphish, urlhaus, google = await asyncio.gather(
                check_openphish(analysis_url),
                check_urlhaus(analysis_url),
                check_google_safe_browsing(analysis_url),
            )
            intel = {"openphish": openphish, "urlhaus": urlhaus, "google_safe_browsing": google}
            ml = await run_in_threadpool(predict_url, analysis_url, selected_models)

        verdict, score, reasons = assess_risk(intel, ml, resolution)
        if resolution.get("status") == "blocked":
            reasons.insert(0, "The destination was blocked by SSRF protection and was not fetched or submitted to threat services.")
        base.update({
            "resolved_url": resolution.get("resolved_url"),
            "redirect_chain": resolution.get("redirect_chain", []),
            "verdict": verdict, "risk_score": score, "reasons": reasons,
            "threat_intelligence": intel, "ml": ml,
            "analysis": {
                "url_valid": True,
                "redirect_status": resolution.get("status"),
                "resolved": resolution.get("status") == "resolved",
                "resolution_detail": resolution.get("detail"),
                "selected_models": selected_models,
            },
        })
        return base
    except ValueError as exc:
        return {
            "ok": False, "scan_id": scan_id, "payload_type": "error",
            "display_value": payload[:300], "original_url": None, "resolved_url": None,
            "redirect_chain": [], "verdict": "unknown", "risk_score": None,
            "reasons": [str(exc)], "threat_intelligence": None, "ml": None, "analysis": {},
        }
    except Exception:
        logger.exception("Unexpected scan error (%s)", scan_id)
        return {
            "ok": False, "scan_id": scan_id, "payload_type": "error",
            "display_value": payload[:300], "original_url": None, "resolved_url": None,
            "redirect_chain": [], "verdict": "unknown", "risk_score": None,
            "reasons": ["The scan could not be completed due to an internal analysis error."],
            "threat_intelligence": None, "ml": None, "analysis": {},
        }
