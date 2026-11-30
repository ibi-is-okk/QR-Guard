"""Train the classical models.

Feature-based (hand-crafted extract_features): Logistic Regression, Random Forest, XGBoost.
Text-based (comparison only): char n-gram (1-5) TF-IDF + Logistic Regression.

Each model is tuned on a small grid by validation ROC-AUC. Decision thresholds are
chosen on validation for every FPR in `report_fprs`; the one for `deploy_fpr` is what
qrguard_ml serves (one malicious vote makes a scan Suspicious, so FPR matters).

Outputs in ml/models/: lr.joblib, rf.joblib, xgb.json, char_lr.joblib,
thresholds.json, feature_names.json, train_info.json.
"""
import itertools
import json
import time

import joblib
import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from common import MODELS_DIR, feature_matrix, load_params, load_split
from qrguard_ml.features import FEATURE_NAMES, normalize_for_model

FILES = {"logistic_regression": "lr.joblib", "random_forest": "rf.joblib", "xgboost": "xgb.json",
         "char_ngram_lr": "char_lr.joblib"}


def threshold_for_fpr(y, scores, max_fpr):
    """Highest-recall threshold whose FPR on (y, scores) stays <= max_fpr."""
    fpr, tpr, thr = roc_curve(y, scores)
    ok = np.where(fpr <= max_fpr)[0]
    best = ok[np.argmax(tpr[ok])]
    return float(min(thr[best], 1.0)), float(fpr[best]), float(tpr[best])


def threshold_entry(y, scores, report_fprs, deploy_fpr):
    """thresholds.json entry, the format qrguard_ml.transformer.deployed_threshold reads."""
    by_fpr, val = {}, {}
    for target in report_fprs:
        t, f, r = threshold_for_fpr(y, scores, target)
        by_fpr[str(target)] = t
        val[str(target)] = {"threshold": t, "val_fpr": f, "val_recall": r}
    return {"deployed_fpr": deploy_fpr, "threshold": by_fpr[str(deploy_fpr)], "by_fpr": by_fpr}, val


def grid(spec: dict):
    keys = [k for k, v in spec.items() if isinstance(v, list)]
    fixed = {k: v for k, v in spec.items() if not isinstance(v, list)}
    for values in itertools.product(*(spec[k] for k in keys)):
        yield {**fixed, **dict(zip(keys, values))}


def main():
    params = load_params()
    tp = params["train"]
    seed, deploy_fpr, report_fprs = tp["seed"], tp["deploy_fpr"], tp["report_fprs"]
    assert deploy_fpr in report_fprs
    feature_names = [f for f in FEATURE_NAMES if f not in set(params["features"]["exclude"])]

    train, val = load_split("train"), load_split("val")
    y_train, y_val = train["label"].to_numpy(), val["label"].to_numpy()
    t0 = time.perf_counter()
    X = {"features": (feature_matrix(train["url"], feature_names), feature_matrix(val["url"], feature_names)),
         # Text models see exactly what serving sees: normalize_for_model(url).
         "text": ([normalize_for_model(u) for u in train["url"]], [normalize_for_model(u) for u in val["url"]])}
    print(f"Inputs: {len(feature_names)} features, {len(y_train)} train / {len(y_val)} val rows "
          f"({time.perf_counter() - t0:.0f}s)")

    builders = {
        "logistic_regression": ("features", lambda p: make_pipeline(
            StandardScaler(), LogisticRegression(C=p["C"], max_iter=p["max_iter"], random_state=seed))),
        "random_forest": ("features", lambda p: RandomForestClassifier(
            n_estimators=p["n_estimators"], max_depth=p["max_depth"], min_samples_leaf=p["min_samples_leaf"],
            n_jobs=-1, random_state=seed)),
        "xgboost": ("features", lambda p: XGBClassifier(
            n_estimators=p["n_estimators"], max_depth=p["max_depth"], learning_rate=p["learning_rate"],
            subsample=p["subsample"], colsample_bytree=p["colsample_bytree"],
            early_stopping_rounds=p["early_stopping_rounds"], eval_metric="logloss",
            tree_method="hist", n_jobs=-1, random_state=seed)),
        "char_ngram_lr": ("text", lambda p: make_pipeline(
            TfidfVectorizer(analyzer="char", ngram_range=(p["ngram_min"], p["ngram_max"]), min_df=p["min_df"],
                            max_features=p["max_features"], sublinear_tf=True, lowercase=False, dtype=np.float32),
            LogisticRegression(C=p["C"], max_iter=p["max_iter"], random_state=seed))),
    }

    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    thresholds, info = {}, {}
    for name, (kind, build) in builders.items():
        X_train, X_val = X[kind]
        best = None
        for p in grid(tp[name]):
            start = time.perf_counter()
            model = build(p)
            if name == "xgboost":
                model.fit(X_train, y_train, eval_set=[(X_val, y_val)], verbose=False)
            else:
                model.fit(X_train, y_train)
            auc = roc_auc_score(y_val, model.predict_proba(X_val)[:, 1])
            print(f"  {name} {p}: val ROC-AUC {auc:.4f} ({time.perf_counter() - start:.0f}s)")
            if best is None or auc > best[0]:
                best = (auc, p, model, time.perf_counter() - start)
        auc, p, model, fit_s = best
        scores = model.predict_proba(X_val)[:, 1]
        entry, val_detail = threshold_entry(y_val, scores, report_fprs, deploy_fpr)
        if name == "xgboost":
            p = {**p, "best_iteration": int(model.best_iteration)}
            model.save_model(MODELS_DIR / FILES[name])
        else:
            joblib.dump(model, MODELS_DIR / FILES[name], compress=3)
        thresholds[name] = entry
        info[name] = {"params": p, "input": kind, "val_roc_auc": auc, "val_thresholds": val_detail,
                      "fit_seconds": fit_s, "file": FILES[name]}
        print(f"{name}: best {p}, val AUC {auc:.4f}, " + ", ".join(
            f"FPR {k}: t={v['threshold']:.4f} recall={v['val_recall']:.4f}" for k, v in val_detail.items()))

    (MODELS_DIR / "thresholds.json").write_text(json.dumps(thresholds, indent=2))
    (MODELS_DIR / "feature_names.json").write_text(json.dumps(feature_names, indent=2))
    (MODELS_DIR / "train_info.json").write_text(json.dumps(info, indent=2))


if __name__ == "__main__":
    main()
