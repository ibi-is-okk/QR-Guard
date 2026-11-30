"""DistilBERT text serialisation and lazy inference.

torch and transformers are imported only when a DistilBERT prediction is
requested, so the backend starts without them installed.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from urllib.parse import urlsplit

from .features import normalize_for_model
from .paths import model_dir

DISPLAY_NAME = "DistilBERT"
MAX_LENGTH = 128

_lock = threading.Lock()
_cache: dict = {}


def url_to_transformer_text(url: str) -> str:
    """Spell the URL structure out so WordPiece sees separate, labelled parts.

    "https://login.example.com/account?id=42" becomes
    "scheme https host login . example . com path account query id = 42".
    URLs without a scheme (all model inputs after normalisation) get "scheme none".
    """
    text = (url or "").strip()
    scheme = "none"
    match = re.match(r"^([a-z][a-z0-9+.-]*)://", text, re.I)
    if match:
        scheme = match.group(1).lower()
        text = text[match.end():]
    try:
        parts = urlsplit("//" + text)
        host, path, query = parts.netloc.lower(), parts.path, parts.query
    except ValueError:
        host, path, query = text, "", ""
    host_text = " . ".join(p for p in host.split(".") if p)
    path_text = " / ".join(p for p in path.split("/") if p)
    query_text = " & ".join(
        " = ".join(kv.split("=", 1)) if "=" in kv else kv for kv in query.split("&") if kv
    )
    return f"scheme {scheme} host {host_text} path {path_text} query {query_text}".strip()


def deployed_threshold(entry) -> float:
    """Decision threshold from a thresholds entry.

    Entry format (classical thresholds.json values and distilbert/thresholds.json):
      {"deployed_fpr": 0.02, "threshold": <t at 2% FPR>,
       "by_fpr": {"0.01": t1, "0.02": t2, "0.05": t5}}
    A bare number is accepted for older artifacts.
    """
    if isinstance(entry, (int, float)):
        return float(entry)
    return float(entry["threshold"])


def distilbert_dir() -> Path:
    return model_dir() / "distilbert"


def distilbert_installed() -> tuple[bool, str]:
    import importlib.util

    directory = distilbert_dir()
    if not (directory / "config.json").exists():
        return False, "No DistilBERT artifact (distilbert/config.json) in the model directory."
    if not (directory / "thresholds.json").exists():
        return False, "DistilBERT artifact has no thresholds.json; refusing to guess a decision threshold."
    missing = [m for m in ("torch", "transformers") if importlib.util.find_spec(m) is None]
    if missing:
        return False, "Missing optional dependency: " + ", ".join(missing) + " (pip install qrguard-ml[transformer])."
    return True, "DistilBERT artifact installed."


def load_hf_classifier(directory: Path):
    """(model, tokenizer, deployed threshold, max_length) for a saved HF artifact; cached.

    The artifact directory holds save_pretrained() output, thresholds.json and
    qrguard_config.json ({"max_length": ...}) written by the Colab notebook.
    """
    key = str(directory)
    with _lock:
        if key not in _cache:
            import torch  # noqa: F401  (lazy optional dependency)
            from transformers import AutoModelForSequenceClassification, AutoTokenizer

            tokenizer = AutoTokenizer.from_pretrained(directory)
            model = AutoModelForSequenceClassification.from_pretrained(directory)
            model.eval()
            threshold = deployed_threshold(json.loads((directory / "thresholds.json").read_text()))
            config_file = directory / "qrguard_config.json"
            max_length = MAX_LENGTH
            if config_file.exists():
                max_length = int(json.loads(config_file.read_text()).get("max_length", MAX_LENGTH))
            _cache[key] = (model, tokenizer, threshold, max_length)
        return _cache[key]


def hf_score(directory: Path, url: str) -> tuple[float, float]:
    """P(malicious) (label 1) and deployed threshold for one URL."""
    import torch

    model, tokenizer, threshold, max_length = load_hf_classifier(directory)
    text = url_to_transformer_text(normalize_for_model(url))
    inputs = tokenizer(text, truncation=True, max_length=max_length, return_tensors="pt")
    with torch.no_grad():
        probs = torch.softmax(model(**inputs).logits.float(), dim=-1)[0]
    return float(probs[1]), threshold


def predict_distilbert(url: str) -> dict:
    ok, detail = distilbert_installed()
    if not ok:
        return {"status": "unavailable", "prediction": None, "score": None, "model": DISPLAY_NAME, "detail": detail}
    try:
        score, threshold = hf_score(distilbert_dir(), url)
    except Exception as exc:  # never let an optional model break a scan
        return {"status": "unavailable", "prediction": None, "score": None, "model": DISPLAY_NAME,
                "detail": f"DistilBERT failed to run ({type(exc).__name__})."}
    malicious = score >= threshold
    return {
        "status": "available",
        "prediction": "malicious" if malicious else "legitimate",
        "score": round(score, 4),
        "model": DISPLAY_NAME,
        "detail": f"{DISPLAY_NAME}: {score:.0%} malicious probability (flags at {threshold:.0%}).",
    }
