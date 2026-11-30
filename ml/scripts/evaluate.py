"""Evaluate the classical models on the hostname-disjoint test set and log them to MLflow.

    python scripts/evaluate.py                       # all classical models
    python scripts/evaluate.py --models xgboost

For every model, ml/reports/metrics/<name>.json holds (same schema as the Colab notebook):
  test metrics at the deployed threshold (validation-tuned for FPR <= deploy_fpr),
  recall / FPR on test at the 1%, 2% and 5% FPR validation thresholds,
  detection rate on the held-out fresh OpenPhish snapshot,
  single-URL CPU latency (one thread, feature extraction included) and size on disk.
Figures go to ml/reports/figures/<name>_{cm,roc}.png, per-URL scores to
ml/reports/scores/<name>_{test,fresh}.csv (url,label,score; same layout as the Colab notebook).
"""
import argparse
import json
import random
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.metrics import (ConfusionMatrixDisplay, RocCurveDisplay, accuracy_score, confusion_matrix,  # noqa: E402
                             f1_score, precision_score, recall_score, roc_auc_score)

from common import MODELS_DIR, REPORTS_DIR, load_fresh_urls, load_params, load_split, setup_mlflow  # noqa: E402

CLASSICAL = ("logistic_regression", "random_forest", "xgboost", "char_ngram_lr")
DEPLOYED = {"random_forest", "xgboost", "distilbert"}


def pct_key(fpr) -> str:
    return f"{round(float(fpr) * 100)}pct"


def compute_metrics(y, scores, threshold_entry, fresh_scores=None) -> dict:
    """All test metrics for one model. threshold_entry is a thresholds.json entry."""
    y, scores = np.asarray(y), np.asarray(scores)
    threshold = float(threshold_entry["threshold"])
    pred = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    m = {
        "accuracy": accuracy_score(y, pred),
        "precision": precision_score(y, pred, zero_division=0),
        "recall": recall_score(y, pred, zero_division=0),
        "f1": f1_score(y, pred, zero_division=0),
        "fpr": fp / (fp + tn) if (fp + tn) else 0.0,
        "roc_auc": roc_auc_score(y, scores),
        "tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp),
        "threshold": threshold, "deployed_fpr": float(threshold_entry["deployed_fpr"]),
        "thresholds_by_fpr": {k: float(v) for k, v in threshold_entry["by_fpr"].items()},
        "n_test": int(len(y)),
    }
    neg, pos = y == 0, y == 1
    for target, t in threshold_entry["by_fpr"].items():
        key = pct_key(target)
        m[f"recall_at_fpr_{key}"] = float((scores[pos] >= t).mean())
        m[f"test_fpr_at_fpr_{key}"] = float((scores[neg] >= t).mean())
    if fresh_scores is not None and len(fresh_scores):
        fresh_scores = np.asarray(fresh_scores)
        m["fresh_n"] = int(len(fresh_scores))
        m["fresh_detection_rate"] = float((fresh_scores >= threshold).mean())
        for target, t in threshold_entry["by_fpr"].items():
            m[f"fresh_detection_at_fpr_{pct_key(target)}"] = float((fresh_scores >= t).mean())
    return m


def save_figures(name, y, scores, threshold):
    fig_dir = REPORTS_DIR / "figures"
    fig_dir.mkdir(parents=True, exist_ok=True)
    pred = (np.asarray(scores) >= threshold).astype(int)
    ConfusionMatrixDisplay.from_predictions(y, pred, display_labels=["legitimate", "malicious"], cmap="Blues")
    plt.title(f"{name} (threshold {threshold:.3f})")
    cm_path = fig_dir / f"{name}_cm.png"
    plt.savefig(cm_path, dpi=120, bbox_inches="tight")
    plt.close("all")
    RocCurveDisplay.from_predictions(y, scores, name=name)
    plt.plot([0, 1], [0, 1], "k--", lw=0.8)
    roc_path = fig_dir / f"{name}_roc.png"
    plt.savefig(roc_path, dpi=120, bbox_inches="tight")
    plt.close("all")
    return [cm_path, roc_path]


def save_scores(name, urls, labels, scores, split, out_dir=None):
    """Per-URL scores, so comparison figures (ROC) can be redrawn without the models."""
    import pandas as pd

    out_dir = out_dir or REPORTS_DIR / "scores"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{name}_{split}.csv"
    pd.DataFrame({"url": list(urls), "label": labels, "score": np.round(np.asarray(scores, dtype=float), 6)}
                 ).to_csv(path, index=False)
    return path


def write_and_log(name, metrics, figures, params=None, artifact=None, family="classical", out_dir=None,
                  artifacts=()):
    out_dir = out_dir or REPORTS_DIR / "metrics"
    out_dir.mkdir(parents=True, exist_ok=True)
    metrics = {**metrics, "model": name, "family": family, "deployed_in_app": name in DEPLOYED}
    (out_dir / f"{name}.json").write_text(json.dumps(metrics, indent=2))
    mlflow = setup_mlflow()
    with mlflow.start_run(run_name=name):
        mlflow.set_tags({"model_family": family, "deployed_in_app": str(name in DEPLOYED)})
        flat = {}
        for key, value in (params or {}).items():
            if isinstance(value, dict):
                flat.update({f"{key}.{k}": v for k, v in value.items()})
            else:
                flat[key] = value
        flat.update({f"threshold_at_fpr_{pct_key(k)}": v for k, v in metrics.get("thresholds_by_fpr", {}).items()})
        if flat:
            mlflow.log_params(flat)
        mlflow.log_metrics({k: float(v) for k, v in metrics.items()
                            if isinstance(v, (int, float)) and not isinstance(v, bool)})
        for fig in figures:
            mlflow.log_artifact(str(fig), artifact_path="figures")
        mlflow.log_artifact(str(out_dir / f"{name}.json"), artifact_path="metrics")
        for path in ([artifact] if artifact is not None else []) + list(artifacts):
            if path.exists():
                mlflow.log_artifact(str(path), artifact_path="model")
    shown = ("accuracy", "precision", "recall", "f1", "fpr", "roc_auc", "recall_at_fpr_1pct", "recall_at_fpr_2pct",
             "recall_at_fpr_5pct", "fresh_detection_rate", "latency_ms_per_url", "model_size_mb")
    print(f"{name}: " + ", ".join(f"{k}={metrics[k]:.4f}" for k in shown if k in metrics))
    return metrics


def evaluate_classical(names, latency_samples, seed):
    import gc

    from qrguard_ml.predict import CLASSIC_FILES, TEXT_MODELS, _classic_cache, classic_score, load_classic
    from qrguard_ml.features import normalize_for_model
    from common import feature_matrix

    test = load_split("test")
    y = test["label"].to_numpy()
    fresh = load_fresh_urls()
    thresholds = json.loads((MODELS_DIR / "thresholds.json").read_text())
    train_info = json.loads((MODELS_DIR / "train_info.json").read_text())
    latency_urls = random.Random(seed).sample(list(test["url"]), min(latency_samples, len(test)))

    def batch_scores(model, feature_names, urls):
        if feature_names is None:
            return model.predict_proba([normalize_for_model(u) for u in urls])[:, 1]
        return model.predict_proba(feature_matrix(urls, feature_names))[:, 1]

    for name in names:
        model, _, feature_names = load_classic(name)
        scores = batch_scores(model, feature_names, test["url"])
        fresh_scores = batch_scores(model, feature_names, fresh) if fresh else None
        metrics = compute_metrics(y, scores, thresholds[name], fresh_scores)
        save_scores(name, test["url"], y, scores, "test")
        if fresh:
            save_scores(name, fresh, None, fresh_scores, "fresh")
        for url in latency_urls[:20]:  # warm-up
            classic_score(name, url)
        start = time.perf_counter()
        for url in latency_urls:  # one URL per call, input preparation included
            classic_score(name, url)
        metrics["latency_ms_per_url"] = (time.perf_counter() - start) * 1000 / len(latency_urls)
        metrics["latency_samples"] = len(latency_urls)
        metrics["latency_device"] = "cpu, 1 thread"
        artifact = MODELS_DIR / CLASSIC_FILES[name]
        metrics["model_size_mb"] = artifact.stat().st_size / 1e6
        info = train_info[name]
        metrics["val_roc_auc"] = info["val_roc_auc"]
        figures = save_figures(name, y, scores, metrics["threshold"])
        write_and_log(name, metrics, figures, artifact=artifact,
                      params={"params": info["params"], "input": "text" if name in TEXT_MODELS else
                              f"{len(feature_names)} hand-crafted features"})
        _classic_cache.pop(name, None)  # one model in memory at a time (the forest alone is large)
        del model, scores, fresh_scores
        gc.collect()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--models", nargs="+", default=list(CLASSICAL), choices=CLASSICAL)
    args = parser.parse_args()
    ep = load_params()["evaluate"]
    evaluate_classical(args.models, ep["latency_samples"], ep["seed"])


if __name__ == "__main__":
    main()
