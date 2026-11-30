"""Per-scan inference used by the backend (`from qrguard_ml import predict_url`).

Result shape (consumed by backend/app/risk.py and the frontend report):
  status:  available | partial | unavailable | disabled
  prediction: "malicious" | "legitimate" | None  (malicious if any completed model says so)
  score:   max P(malicious) of completed models, 0-1, or None
  models:  {random_forest, xgboost, distilbert} -> {status, prediction, score, model, detail}

Known-good domains (allowlist.py): if the URL is on a Tranco top-N registered domain that
is not a user-content platform, every completed model result is reported as "legitimate"
with its raw score kept in `score` and the reason in `detail`.
"""
from __future__ import annotations

import json
import threading

from .allowlist import apply_allowlist, trusted_domain
from .features import extract_features, normalize_for_model
from .paths import model_dir
from .transformer import DISPLAY_NAME as DISTILBERT_NAME
from .transformer import deployed_threshold, distilbert_installed, predict_distilbert

MODEL_KEYS = ("random_forest", "xgboost", "distilbert")
CLASSIC_FILES = {
    "random_forest": "rf.joblib",
    "xgboost": "xgb.json",
    # Offline comparison only, never served:
    "logistic_regression": "lr.joblib",
    "char_ngram_lr": "char_lr.joblib",
}
TEXT_MODELS = {"char_ngram_lr"}  # take the normalised URL string, not extract_features
DISPLAY_NAMES = {
    "random_forest": "Random Forest",
    "xgboost": "XGBoost",
    "logistic_regression": "Logistic Regression",
    "char_ngram_lr": "Char n-gram TF-IDF + LR",
    "distilbert": DISTILBERT_NAME,
}

_lock = threading.Lock()
_classic_cache: dict[str, tuple] = {}


def _read_json(name: str):
    return json.loads((model_dir() / name).read_text())


def load_classic(key: str):
    """Return (model, threshold, feature_names); cached after the first load."""
    with _lock:
        if key in _classic_cache:
            return _classic_cache[key]
        path = model_dir() / CLASSIC_FILES[key]
        if not path.exists():
            raise FileNotFoundError(f"No trained {DISPLAY_NAMES[key]} artifact ({path.name}) in the model directory.")
        threshold = deployed_threshold(_read_json("thresholds.json")[key])
        feature_names = None if key in TEXT_MODELS else list(_read_json("feature_names.json"))
        if key == "xgboost":
            from xgboost import XGBClassifier

            model = XGBClassifier()
            model.load_model(path)
        else:
            import joblib

            model = joblib.load(path)
        # One URL per call: a worker pool per prediction costs far more than it saves.
        if "n_jobs" in model.get_params():
            model.set_params(n_jobs=1)
        _classic_cache[key] = (model, threshold, feature_names)
        return _classic_cache[key]


def classic_score(key: str, url: str) -> tuple[float, float]:
    """P(malicious) and decision threshold for one URL."""
    import numpy as np

    model, threshold, feature_names = load_classic(key)
    if feature_names is None:
        return float(model.predict_proba([normalize_for_model(url)])[0, 1]), threshold
    features = extract_features(url)
    row = np.asarray([[features[name] for name in feature_names]], dtype=np.float32)
    return float(model.predict_proba(row)[0, 1]), threshold


def _result(status, model, detail, prediction=None, score=None):
    return {"status": status, "prediction": prediction, "score": score, "model": model, "detail": detail}


def _predict_classic(key: str, url: str) -> dict:
    name = DISPLAY_NAMES[key]
    try:
        score, threshold = classic_score(key, url)
    except FileNotFoundError as exc:
        return _result("unavailable", name, f"{exc} Train it with ml/scripts/train_classical.py.")
    except Exception as exc:
        return _result("unavailable", name, f"{name} failed to run ({type(exc).__name__}).")
    malicious = score >= threshold
    return _result(
        "available", name,
        f"{name}: {score:.0%} malicious probability (flags at {threshold:.0%}).",
        prediction="malicious" if malicious else "legitimate",
        score=round(score, 4),
    )


def predict_url(url: str, selected: dict | None = None) -> dict:
    if selected is None:
        selected = {key: True for key in MODEL_KEYS}
    requested = {key: bool(selected.get(key, False)) for key in MODEL_KEYS}
    enabled = [key for key in MODEL_KEYS if requested[key]]

    models = {}
    for key in MODEL_KEYS:
        if not requested[key]:
            models[key] = _result("disabled", DISPLAY_NAMES[key], f"{DISPLAY_NAMES[key]} was switched off for this scan.")
        elif key == "distilbert":
            models[key] = predict_distilbert(url)
        else:
            models[key] = _predict_classic(key, url)

    match = trusted_domain(url) if enabled else None
    if match:
        models = {key: apply_allowlist(result, match) for key, result in models.items()}

    completed = [models[key] for key in enabled if models[key]["status"] == "available"]
    if not enabled:
        status = "disabled"
    elif not completed:
        status = "unavailable"
    elif len(completed) == len(enabled):
        status = "available"
    else:
        status = "partial"

    prediction = score = model = None
    if completed:
        prediction = "malicious" if any(r["prediction"] == "malicious" for r in completed) else "legitimate"
        score = max(r["score"] for r in completed)
        model = ", ".join(r["model"] for r in completed)

    return {
        "status": status,
        "prediction": prediction,
        "score": score,
        "model": model,
        "requested_models": requested,
        "enabled_models": enabled,
        "models": models,
    }


def get_model_status() -> dict:
    status = {}
    for key in ("random_forest", "xgboost"):
        path = model_dir() / CLASSIC_FILES[key]
        ok = path.exists() and (model_dir() / "thresholds.json").exists() and (model_dir() / "feature_names.json").exists()
        status[key] = {
            "available": ok,
            "model": DISPLAY_NAMES[key],
            "detail": "Artifact installed." if ok else f"No trained artifact ({path.name}) in the model directory.",
        }
    ok, detail = distilbert_installed()
    status["distilbert"] = {"available": ok, "model": DISTILBERT_NAME, "detail": detail}
    return status
