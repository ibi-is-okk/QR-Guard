"""Compare all 8 URL models: the 4 classical ones (evaluate.py) and the 4 Colab ones
(import_colab_results.py), on the same hostname-disjoint test set and fresh OpenPhish snapshot.

    python scripts/compare.py

Writes ml/reports/comparison.csv and three figures in ml/reports/figures/:
  comparison_recall_fresh.png   recall at 2% FPR and fresh OpenPhish detection, per model
  comparison_roc.png            ROC curves of every model, from the saved per-URL test scores
  comparison_latency_auc.png    single-URL CPU latency (log scale) against ROC-AUC
Models whose results are missing are left out with a warning.
"""
import json
import textwrap
import warnings

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker  # noqa: E402,F401
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from sklearn.metrics import roc_curve  # noqa: E402

from common import REPORTS_DIR  # noqa: E402

COLAB_DIR = REPORTS_DIR / "colab"
FIG_DIR = REPORTS_DIR / "figures"

# key: (display name, family, where its metrics/scores live)
MODELS = {
    "logistic_regression": ("Logistic Regression", "classical", REPORTS_DIR),
    "random_forest": ("Random Forest", "classical", REPORTS_DIR),
    "xgboost": ("XGBoost", "classical", REPORTS_DIR),
    "char_ngram_lr": ("Char n-gram LR", "classical", REPORTS_DIR),
    "cnn": ("Char CNN", "deep_learning", COLAB_DIR),
    "bilstm": ("Char BiLSTM", "deep_learning", COLAB_DIR),
    "distilbert": ("DistilBERT", "transformer", COLAB_DIR),
    "bert": ("BERT", "transformer", COLAB_DIR),
}
DEPLOYED = {"random_forest", "xgboost", "distilbert"}

# One color per family (validated categorical slots 1-3, all pairs, light mode, CVD-safe).
# Slot 3 is under 3:1 contrast on the surface, so every mark is also labelled directly.
FAMILY_COLOR = {"classical": "#2a78d6", "deep_learning": "#eb6834", "transformer": "#1baf7a"}
FAMILY_LABEL = {"classical": "Classical", "deep_learning": "Deep learning (char)", "transformer": "Transformer"}
LINESTYLES = ["-", "--", ":", "-."]  # tells models of one family apart in the ROC plot
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"

COLUMNS = {
    "accuracy": "accuracy", "precision": "precision", "recall": "recall", "f1": "f1", "fpr": "fpr",
    "roc_auc": "roc_auc", "recall_at_fpr_1pct": "recall_at_1pct_fpr", "recall_at_fpr_2pct": "recall_at_2pct_fpr",
    "recall_at_fpr_5pct": "recall_at_5pct_fpr", "fresh_detection_rate": "fresh_openphish_detection",
    "latency_ms_per_url": "cpu_latency_ms", "model_size_mb": "size_mb",
}


def style():
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": INK_2, "axes.labelcolor": INK, "axes.titlecolor": INK,
        "xtick.color": INK_2, "ytick.color": INK_2, "text.color": INK,
        "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.8,
        "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
        "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "legend.frameon": False,
    })


def load():
    rows, scores = [], {}
    for key, (name, family, root) in MODELS.items():
        metrics_path = root / "metrics" / f"{key}.json"
        if not metrics_path.exists():
            warnings.warn(f"{key}: no {metrics_path.relative_to(REPORTS_DIR.parent)}, left out")
            continue
        m = json.loads(metrics_path.read_text())
        row = {"model": key, "display_name": name, "family": family, "deployed": "yes" if key in DEPLOYED else "no"}
        row.update({col: m.get(src, np.nan) for src, col in COLUMNS.items()})
        row["latency_note"] = m.get("latency_device", "")
        rows.append(row)
        score_path = root / "scores" / f"{key}_test.csv"
        if score_path.exists():
            s = pd.read_csv(score_path, usecols=["label", "score"])
            scores[key] = (s["label"].to_numpy(), s["score"].to_numpy())
        else:
            warnings.warn(f"{key}: no saved test scores, left out of the ROC plot")
    return pd.DataFrame(rows), scores


def bar_label(ax, rects, values):
    for rect, v in zip(rects, values):
        if np.isfinite(v):
            ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 0.012, f"{v:.2f}",
                    ha="center", va="bottom", fontsize=7.5, color=INK_2)


def fig_recall_fresh(df):
    fig, ax = plt.subplots(figsize=(11, 4.8))
    x = np.arange(len(df))
    w = 0.38
    colors = [FAMILY_COLOR[f] for f in df["family"]]
    r1 = ax.bar(x - w / 2 - 0.01, df["recall_at_2pct_fpr"], w, color=colors, edgecolor=SURFACE, linewidth=1)
    r2 = ax.bar(x + w / 2 + 0.01, df["fresh_openphish_detection"], w, color=colors, alpha=0.45,
                hatch="///", edgecolor=colors, linewidth=0)
    bar_label(ax, r1, df["recall_at_2pct_fpr"])
    bar_label(ax, r2, df["fresh_openphish_detection"])
    ax.set_xticks(x, [textwrap.fill(n, 11) + ("\n(deployed)" if d == "yes" else "")
                      for n, d in zip(df["display_name"], df["deployed"])], fontsize=9)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Share of malicious URLs flagged")
    ax.grid(axis="x", visible=False)
    handles = [plt.Rectangle((0, 0), 1, 1, color=INK_2),
               plt.Rectangle((0, 0), 1, 1, facecolor=INK_2, alpha=0.45, hatch="///", edgecolor=INK_2, linewidth=0)]
    families = [f for f in FAMILY_COLOR if f in set(df["family"])]
    handles += [plt.Rectangle((0, 0), 1, 1, color=FAMILY_COLOR[f]) for f in families]
    labels = ["Recall at 2% FPR (solid)", "Fresh OpenPhish detection (hatched)"] + [FAMILY_LABEL[f] for f in families]
    ax.legend(handles, labels, ncol=len(labels), loc="lower left", bbox_to_anchor=(0, 1.02), fontsize=8.5,
              borderaxespad=0, handlelength=1.6)
    ax.set_title("Recall at 2% FPR (test) and detection of fresh OpenPhish URLs", pad=34)
    ax.text(0, -0.2, "Both bars use the threshold chosen on validation for FPR <= 2% (the deployed one). "
            "Fresh = held-out OpenPhish snapshot, never used for training or tuning.",
            transform=ax.transAxes, fontsize=8, color=INK_2, va="top")
    return fig


def fig_roc(df, scores):
    fig, (ax_full, ax_zoom) = plt.subplots(1, 2, figsize=(12, 5.2), gridspec_kw={"width_ratios": [1, 1.25]})
    seen = {f: 0 for f in FAMILY_COLOR}
    for _, row in df.sort_values("roc_auc", ascending=False).iterrows():
        if row["model"] not in scores:
            continue
        y, s = scores[row["model"]]
        fpr, tpr, _ = roc_curve(y, s)
        ls = LINESTYLES[seen[row["family"]] % len(LINESTYLES)]
        seen[row["family"]] += 1
        kw = dict(color=FAMILY_COLOR[row["family"]], linestyle=ls, linewidth=2)
        ax_full.plot(fpr, tpr, **kw)
        ax_zoom.plot(fpr, tpr, label=f"{row['display_name']}  (AUC {row['roc_auc']:.3f})", **kw)
    ax_full.plot([0, 1], [0, 1], color=INK_2, linewidth=0.8, linestyle=(0, (2, 3)))
    ax_full.set(xlim=(0, 1), ylim=(0, 1.01), xlabel="False positive rate", ylabel="True positive rate (recall)",
                title="ROC curves, test set")
    ax_zoom.axvline(0.02, color=INK_2, linewidth=0.8, linestyle=(0, (2, 3)))
    ax_zoom.text(0.0205, 0.03, "deployed: 2% FPR", fontsize=8, color=INK_2)
    ax_zoom.set(xlim=(0, 0.1), ylim=(0, 1.01), xlabel="False positive rate", title="Low-FPR region (0-10%)")
    ax_zoom.legend(loc="lower right", fontsize=8.5, title="sorted by ROC-AUC", title_fontsize=8.5)
    names = {"classical": "blue classical", "deep_learning": "orange char deep learning", "transformer": "green transformer"}
    present = [names[f] for f in FAMILY_COLOR if f in set(df["family"])]
    fig.text(0.01, -0.03, f"Color = family ({', '.join(present)}); line style separates models within a family. "
             "Hostname-disjoint test split.", fontsize=8, color=INK_2)
    fig.tight_layout()
    return fig


def fig_latency_auc(df):
    fig, ax = plt.subplots(figsize=(9, 5.4))
    d = df.dropna(subset=["cpu_latency_ms", "roc_auc"])
    for family, g in d.groupby("family"):
        ax.scatter(g["cpu_latency_ms"], g["roc_auc"], s=90, color=FAMILY_COLOR[family], edgecolor=SURFACE,
                   linewidth=2, label=FAMILY_LABEL[family], zorder=3)
    dep = d[d["deployed"] == "yes"]
    ax.scatter(dep["cpu_latency_ms"], dep["roc_auc"], s=260, facecolor="none", edgecolor=INK, linewidth=1.2,
               label="Deployed in the app", zorder=2)
    auc_span = (d["roc_auc"].max() - d["roc_auc"].min()) or 0.01
    for _, r in d.iterrows():
        # Label on the right unless another point sits just right of this one at about the same height.
        crowded = ((d["cpu_latency_ms"] > r["cpu_latency_ms"]) & (d["cpu_latency_ms"] < r["cpu_latency_ms"] * 4)
                   & ((d["roc_auc"] - r["roc_auc"]).abs() < auc_span * 0.05)).any()
        ax.annotate(r["display_name"], (r["cpu_latency_ms"], r["roc_auc"]), xytext=(-13 if crowded else 13, -3),
                    textcoords="offset points", ha="right" if crowded else "left", fontsize=9, color=INK)
    ax.set_xscale("log")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:g}"))
    lo, hi = d["cpu_latency_ms"].min(), d["cpu_latency_ms"].max()
    ax.set_xlim(lo / 2, hi * 6)
    pad = (d["roc_auc"].max() - d["roc_auc"].min()) * 0.08 or 0.01
    ax.set_ylim(d["roc_auc"].min() - pad, d["roc_auc"].max() + pad)
    ax.set_xlabel("Single-URL CPU latency, ms (log scale, 1 thread, preprocessing included)")
    ax.set_ylabel("ROC-AUC (test)")
    ax.set_title("Speed vs ranking quality", pad=30)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1.01), ncol=4, fontsize=8.5, borderaxespad=0)
    fig.tight_layout()
    return fig


def main():
    style()
    df, scores = load()
    if df.empty:
        raise SystemExit("No metrics found: run evaluate.py and import_colab_results.py first.")
    order = {k: i for i, k in enumerate(MODELS)}
    df = df.sort_values("model", key=lambda s: s.map(order)).reset_index(drop=True)

    out = df[["model", "family", "deployed", *COLUMNS.values(), "latency_note"]]
    out.round(4).to_csv(REPORTS_DIR / "comparison.csv", index=False)
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    for name, fig in (("comparison_recall_fresh", fig_recall_fresh(df)), ("comparison_roc", fig_roc(df, scores)),
                      ("comparison_latency_auc", fig_latency_auc(df))):
        fig.savefig(FIG_DIR / f"{name}.png", dpi=150, bbox_inches="tight")
        plt.close(fig)

    pd.set_option("display.width", 250)
    shown = out.drop(columns=["latency_note"]).sort_values("roc_auc", ascending=False)
    print(shown.round(4).to_string(index=False))
    print(f"\nWrote {REPORTS_DIR / 'comparison.csv'} and 3 figures in {FIG_DIR}")


if __name__ == "__main__":
    main()
