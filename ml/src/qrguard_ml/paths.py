import os
from pathlib import Path


def model_dir() -> Path:
    """ml/models next to this package, or QRGUARD_MODEL_DIR when set."""
    override = os.environ.get("QRGUARD_MODEL_DIR")
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[2] / "models"
