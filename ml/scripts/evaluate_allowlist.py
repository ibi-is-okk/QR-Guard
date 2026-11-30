"""Effect of the known-good domain allowlist on the three deployed models.

    python scripts/evaluate_allowlist.py

Uses the saved per-URL scores (reports/scores, reports/colab/scores) and each model's
deployed (2% FPR) threshold. "With allowlist" = what predict_url now returns: a URL on a
trusted domain is legitimate whatever the score. A phishing URL on a trusted domain is
therefore a miss, and those are counted.

Writes reports/metrics/allowlist_effect.json and logs one MLflow run per deployed model
plus the app-level combination (a scan is flagged if any of the three models flags it),
tagged evaluation=with_allowlist.
"""
import json
from collections import Counter

import numpy as np
import pandas as pd

from common import MODELS_DIR, REPORTS_DIR, load_split, setup_mlflow
from qrguard_ml.allowlist import load_allowlist, trusted_domain

DEPLOYED = {
    "random_forest": (REPORTS_DIR / "scores", lambda: json.loads((MODELS_DIR / "thresholds.json").read_text())["random_forest"]),
    "xgboost": (REPORTS_DIR / "scores", lambda: json.loads((MODELS_DIR / "thresholds.json").read_text())["xgboost"]),
    "distilbert": (REPORTS_DIR / "colab" / "scores", lambda: json.loads((MODELS_DIR / "distilbert" / "thresholds.json").read_text())),
}
OUT = REPORTS_DIR / "metrics" / "allowlist_effect.json"


def rates(y, flagged):
    tp = int((flagged & (y == 1)).sum()); fp = int((flagged & (y == 0)).sum())
    fn = int((~flagged & (y == 1)).sum()); tn = int((~flagged & (y == 0)).sum())
    return {"fpr": fp / (fp + tn), "recall": tp / (tp + fn), "precision": tp / (tp + fp) if tp + fp else 0.0,
            "accuracy": (tp + tn) / len(y), "fp": fp, "tp": tp, "fn": fn, "tn": tn}


def main():
    allowlist = load_allowlist()
    assert allowlist, "models/allowlist.json missing or disabled: run scripts/build_allowlist.py"

    test, fresh, flags = None, None, {}
    for name, (score_dir, entry) in DEPLOYED.items():
        t = pd.read_csv(score_dir / f"{name}_test.csv", keep_default_na=False)
        f = pd.read_csv(score_dir / f"{name}_fresh.csv", keep_default_na=False)
        if test is None:
            test, fresh = t[["url", "label"]].copy(), f[["url"]].copy()
            test["trusted"] = [trusted_domain(u) is not None for u in test["url"]]
            fresh["trusted"] = [trusted_domain(u) is not None for u in fresh["url"]]
        assert (t["url"].to_numpy() == test["url"].to_numpy()).all(), f"{name}: test rows not aligned"
        assert (f["url"].to_numpy() == fresh["url"].to_numpy()).all(), f"{name}: fresh rows not aligned"
        threshold = float(entry()["threshold"])
        flags[name] = (t["score"].to_numpy() >= threshold, f["score"].to_numpy() >= threshold, threshold)

    y = test["label"].to_numpy()
    t_trust, f_trust = test["trusted"].to_numpy(), fresh["trusted"].to_numpy()
    split = load_split("test")
    assert (split["url"].to_numpy() == test["url"].to_numpy()).all(), "scores not in test.csv order"
    source = split["source"].to_numpy()
    flags["any_of_three"] = (np.any([flags[k][0] for k in DEPLOYED], axis=0),
                             np.any([flags[k][1] for k in DEPLOYED], axis=0), None)

    result = {
        "allowlist": {"source": allowlist["source"], "list_id": allowlist.get("list_id"),
                      "created_on": allowlist.get("created_on"), "domains": len(allowlist["domains"])},
        "test": {"n": int(len(y)), "benign_trusted": int((t_trust & (y == 0)).sum()),
                 "malicious_trusted": int((t_trust & (y == 1)).sum()),
                 "benign_trusted_share": float((t_trust & (y == 0)).sum() / (y == 0).sum())},
        "fresh": {"n": int(len(f_trust)), "trusted": int(f_trust.sum()),
                  "trusted_domains": dict(Counter(trusted_domain(u)["domain"] for u in fresh["url"][f_trust]))},
        "malicious_test_trusted_top_domains": dict(Counter(
            trusted_domain(u)["domain"] for u in test["url"][t_trust & (y == 1)]).most_common(15)),
        "models": {},
    }
    # Trusted URLs per split, label and source (the exclusion list was designed on validation).
    by_source = {}
    for split in ("val", "test"):
        df = load_split(split)
        df["trusted"] = [trusted_domain(u) is not None for u in df["url"]]
        tr = df[df["trusted"]]
        by_source[split] = {f"{'malicious' if lab else 'legitimate'}/{src}": int(n)
                            for (lab, src), n in tr.groupby(["label", "source"]).size().items()}
    result["trusted_by_split_and_source"] = by_source

    mlflow = setup_mlflow()
    for name, (test_flag, fresh_flag, threshold) in flags.items():
        without, with_ = rates(y, test_flag), rates(y, test_flag & ~t_trust)
        row = {"threshold": threshold, "without": without, "with": with_,
               "fresh_detection_without": float(fresh_flag.mean()),
               "fresh_detection_with": float((fresh_flag & ~f_trust).mean()),
               "fresh_lost_to_allowlist": int((fresh_flag & f_trust).sum()),
               "test_fp_removed": without["fp"] - with_["fp"], "test_tp_lost": without["tp"] - with_["tp"]}
        # Recall per malicious source: Kaggle (older, noisier labels) vs PhishTank + PhiUSIIL (recent phishing).
        for name_src, mask in (("kaggle", (y == 1) & (source == "kaggle")),
                               ("phishtank_phiusiil", (y == 1) & (source != "kaggle"))):
            row[f"recall_{name_src}_without"] = float(test_flag[mask].mean())
            row[f"recall_{name_src}_with"] = float((test_flag & ~t_trust)[mask].mean())
            row[f"n_malicious_{name_src}"] = int(mask.sum())
        result["models"][name] = row
        with mlflow.start_run(run_name=f"{name}_with_allowlist"):
            mlflow.set_tags({"evaluation": "with_allowlist", "model": name,
                             "deployed_in_app": "True", "allowlist": result["allowlist"]["source"]})
            mlflow.log_params({"allowlist_list_id": result["allowlist"]["list_id"],
                               "allowlist_domains": result["allowlist"]["domains"],
                               **({"threshold": threshold} if threshold is not None else {"rule": "any model flags"})})
            mlflow.log_metrics({
                **{f"{k}_without_allowlist": v for k, v in without.items()},
                **{f"{k}_with_allowlist": v for k, v in with_.items()},
                "fresh_detection_without_allowlist": row["fresh_detection_without"],
                "fresh_detection_with_allowlist": row["fresh_detection_with"],
                "fresh_lost_to_allowlist": row["fresh_lost_to_allowlist"],
                **{k: v for k, v in row.items() if k.startswith("recall_")},
                "test_benign_trusted": result["test"]["benign_trusted"],
                "test_malicious_trusted": result["test"]["malicious_trusted"],
            })
            mlflow.log_dict(result, "allowlist_effect.json")
        print(f"{name:14s} FPR {without['fpr']:.4f} -> {with_['fpr']:.4f}  recall {without['recall']:.4f} -> "
              f"{with_['recall']:.4f}  fresh {row['fresh_detection_without']:.4f} -> {row['fresh_detection_with']:.4f}  "
              f"recall kaggle {row['recall_kaggle_without']:.4f} -> {row['recall_kaggle_with']:.4f}  "
              f"recall phishtank+phiusiil {row['recall_phishtank_phiusiil_without']:.4f} -> "
              f"{row['recall_phishtank_phiusiil_with']:.4f}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(result, indent=2))
    print(json.dumps({k: result[k] for k in ("allowlist", "test", "fresh", "malicious_test_trusted_top_domains",
                                              "trusted_by_split_and_source")}, indent=1))


if __name__ == "__main__":
    main()
