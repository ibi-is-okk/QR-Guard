"""Shared helpers for the ML scripts (paths, params, feature matrices, MLflow)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from qrguard_ml.features import extract_features

ML_ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ML_ROOT / "data"
MODELS_DIR = ML_ROOT / "models"
REPORTS_DIR = ML_ROOT / "reports"
MLFLOW_URI = f"sqlite:///{(ML_ROOT / 'mlflow.db').as_posix()}"
MLFLOW_EXPERIMENT = "qrguard-url-classification"


def load_params() -> dict:
    return yaml.safe_load((ML_ROOT / "params.yaml").read_text())


def load_split(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / "processed" / f"{name}.csv", dtype={"url": str, "label": int}, keep_default_na=False)


def load_fresh_urls() -> list[str]:
    """All held-out OpenPhish snapshot URLs (ml/data/fresh/openphish_*.txt), de-duplicated."""
    urls = set()
    for path in sorted((DATA_DIR / "fresh").glob("openphish_*.txt")):
        urls.update(line.strip() for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    return sorted(urls)


def feature_matrix(urls, feature_names) -> np.ndarray:
    rows = [extract_features(u) for u in urls]
    return np.asarray([[r[n] for n in feature_names] for r in rows], dtype=np.float32)


def setup_mlflow():
    import mlflow

    mlflow.set_tracking_uri(MLFLOW_URI)
    if mlflow.get_experiment_by_name(MLFLOW_EXPERIMENT) is None:
        mlflow.create_experiment(MLFLOW_EXPERIMENT, artifact_location=(ML_ROOT / "mlartifacts").as_uri())
    mlflow.set_experiment(MLFLOW_EXPERIMENT)
    return mlflow
