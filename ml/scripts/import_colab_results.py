"""Bring the Colab-trained models (train_deep_models.ipynb) into the local project.

    python scripts/import_colab_results.py --models-dir <downloaded>/models --reports-dir <downloaded>/reports

For each of distilbert, bert, cnn, bilstm found in the download:
  1. copies models/<name>/ to ml/models/<name>/ (ml/models/distilbert is what the app serves);
  2. copies its metrics, figures and scores to ml/reports/colab/ (metrics/ and figures/ are
     committed to git; scores/ is tracked with `dvc add reports/colab/scores`);
  3. checks that local CPU scores match the Colab scores on test URLs (same preprocessing);
  4. measures single-URL CPU latency on THIS machine (1 thread, the same 1000 test URLs as
     evaluate.py, preprocessing included) and size on disk, so latency is comparable with
     the classical models;
  5. logs the model to MLflow as its own run (params, metrics, figures, small artifacts).
"""
import argparse
import json
import random
import shutil
import time
from pathlib import Path

import numpy as np
import pandas as pd

from common import MODELS_DIR, REPORTS_DIR, load_params, load_split
from evaluate import write_and_log
from qrguard_ml.features import normalize_for_model

HF_MODELS = ("distilbert", "bert")
CHAR_MODELS = ("cnn", "bilstm")
COLAB_DIR = REPORTS_DIR / "colab"
SCORE_CHECK_N = 500  # test URLs re-scored locally and compared with the Colab scores CSV


def dir_size_mb(path: Path) -> float:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file()) / 1e6


def char_scorer(model_dir: Path):
    import torch

    from char_models import build_model, encode

    cfg = json.loads((model_dir / "config.json").read_text())
    vocab = json.loads((model_dir / "vocab.json").read_text())
    model = build_model(cfg["kind"], cfg["vocab_size"], cfg)
    model.load_state_dict(torch.load(model_dir / "model.pt", map_location="cpu", weights_only=True))
    model.eval()

    def score(url: str) -> float:
        with torch.no_grad():
            x = encode([normalize_for_model(url)], vocab, cfg["max_chars"])
            return float(torch.sigmoid(model(x))[0])
    return score


def hf_scorer(model_dir: Path):
    from qrguard_ml.transformer import hf_score

    return lambda url: hf_score(model_dir, url)[0]


def import_model(name, models_src: Path, reports_src: Path, latency_urls, seed):
    src = models_src / name
    if not (src / "thresholds.json").exists():
        print(f"{name}: not in {models_src}, skipping")
        return None
    dst = MODELS_DIR / name
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst)
    for sub in ("metrics", "figures", "scores"):
        (COLAB_DIR / sub).mkdir(parents=True, exist_ok=True)
    metrics = json.loads((reports_src / "metrics" / f"{name}.json").read_text())
    figures = []
    for fig in sorted((reports_src / "figures").glob(f"{name}_*.png")):
        figures.append(Path(shutil.copy2(fig, COLAB_DIR / "figures" / fig.name)))
    for scores in sorted((reports_src / "scores").glob(f"{name}_*.csv")):
        shutil.copy2(scores, COLAB_DIR / "scores" / scores.name)

    score = hf_scorer(dst) if name in HF_MODELS else char_scorer(dst)

    colab_test = COLAB_DIR / "scores" / f"{name}_test.csv"
    if colab_test.exists():  # same preprocessing locally and on Colab?
        colab = pd.read_csv(colab_test, keep_default_na=False)
        sample = colab.sample(min(SCORE_CHECK_N, len(colab)), random_state=seed)
        diff = np.abs(np.array([score(u) for u in sample["url"]]) - sample["score"].to_numpy())
        metrics["colab_vs_local_max_score_diff"] = float(diff.max())
        metrics["colab_vs_local_mean_score_diff"] = float(diff.mean())
        metrics["colab_vs_local_checked_urls"] = int(len(sample))
        status = "OK" if diff.max() < 0.05 else "MISMATCH: check preprocessing / versions"
        print(f"{name}: local vs Colab scores on {len(sample)} test URLs, max |diff| {diff.max():.6f}, "
              f"mean {diff.mean():.6f} ({status})")

    for url in latency_urls[:20]:  # warm-up
        score(url)
    start = time.perf_counter()
    for url in latency_urls:
        score(url)
    metrics["latency_ms_per_url"] = (time.perf_counter() - start) * 1000 / len(latency_urls)
    metrics["latency_samples"] = len(latency_urls)
    metrics["latency_device"] = "cpu, 1 thread"
    metrics["model_size_mb"] = dir_size_mb(dst)

    small = [p for p in dst.iterdir() if p.suffix == ".json" or (p.suffix == ".pt" and p.stat().st_size < 50e6)]
    return write_and_log(name, metrics, figures, params={"params": metrics.get("params", {})},
                         family=metrics.get("family", "transformer" if name in HF_MODELS else "deep_learning"),
                         out_dir=COLAB_DIR / "metrics", artifacts=small)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models-dir", required=True, type=Path, help="downloaded MyDrive/qrguard/models")
    parser.add_argument("--reports-dir", required=True, type=Path, help="downloaded MyDrive/qrguard/reports")
    parser.add_argument("--models", nargs="+", default=list(HF_MODELS + CHAR_MODELS))
    args = parser.parse_args()

    import torch

    torch.set_num_threads(1)  # same single-threaded conditions as the classical latency numbers
    seed = load_params()["evaluate"]["seed"]
    n = load_params()["evaluate"]["latency_samples"]
    test_urls = list(load_split("test")["url"])
    latency_urls = random.Random(seed).sample(test_urls, min(n, len(test_urls)))  # same sample as evaluate.py

    results = [r for name in args.models if (r := import_model(name, args.models_dir, args.reports_dir,
                                                               latency_urls, seed))]
    classical = [json.loads(p.read_text()) for p in sorted((REPORTS_DIR / "metrics").glob("*.json"))]
    cols = ["model", "accuracy", "precision", "recall", "f1", "fpr", "roc_auc", "recall_at_fpr_1pct",
            "recall_at_fpr_2pct", "recall_at_fpr_5pct", "fresh_detection_rate", "latency_ms_per_url", "model_size_mb"]
    table = pd.DataFrame(classical + results).reindex(columns=cols).sort_values("roc_auc", ascending=False)
    pd.set_option("display.width", 250)
    print(table.round(4).to_string(index=False))
    imported = " ".join(f"models/{r['model']}" for r in results)
    # Metrics JSON and figures stay small and go to git; models and per-URL scores go to DVC.
    print(f"\nTrack the new artifacts with DVC (from ml/):  dvc add {imported} reports/colab/scores  &&  dvc push")


if __name__ == "__main__":
    main()
