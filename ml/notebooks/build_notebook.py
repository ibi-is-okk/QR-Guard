"""Generate train_deep_models.ipynb (run from anywhere with the ml venv active).

The notebook embeds the exact source of the functions it must agree with:
normalize_for_model / url_to_transformer_text (qrguard_ml), threshold selection
(scripts/train_classical.py), test metrics (scripts/evaluate.py) and the char
models (scripts/char_models.py). Re-run this script after changing any of them:
    python ml/notebooks/build_notebook.py
"""
import ast
import inspect
import json
import sys
import textwrap
from pathlib import Path

ML = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ML / "scripts"), str(ML / "src")]

import evaluate  # noqa: E402
import train_classical  # noqa: E402
from qrguard_ml import features, transformer  # noqa: E402

SAMPLES = [
    "https://www.google.com",
    "HTTP://WWW.PayPal-Secure.xyz/Login/Verify?id=1#frag",
    "meezan-bank.online/hbl/kyc",
    "https://login.example.com/account?id=42&x=y",
    "192.168.0.1:8080/a/",
    "https://caseid1008956783495835.web.app/",
]


def src(obj) -> str:
    return textwrap.dedent(inspect.getsource(obj))


def code(text):
    return {"cell_type": "code", "metadata": {}, "execution_count": None, "outputs": [],
            "source": textwrap.dedent(text).strip("\n").splitlines(keepends=True)}


def md(text):
    return {"cell_type": "markdown", "metadata": {}, "source": textwrap.dedent(text).strip("\n").splitlines(keepends=True)}


expected = {u: [features.normalize_for_model(u), transformer.url_to_transformer_text(features.normalize_for_model(u))]
            for u in SAMPLES}

cells = [
    md("""
    # QRGuard: deep learning and transformer URL classifiers

    Trains **char-level CNN**, **char-level BiLSTM**, **DistilBERT** and **BERT** on the *same*
    hostname-disjoint splits as the classical models (no re-splitting), with the same URL
    normalisation, threshold selection and metric code (embedded from the repo by
    `ml/notebooks/build_notebook.py`; regenerate rather than editing these cells).

    **Before running:** Runtime → Change runtime type → GPU (A100 or L4). Upload to
    `MyDrive/qrguard/data/`: `train.csv`, `val.csv`, `test.csv` and `openphish_<date>.txt`.

    Outputs go to `MyDrive/qrguard/models/<model>/` and `MyDrive/qrguard/reports/{metrics,figures,scores}/`.
    Each model has its own section; if one fails, fix it and re-run just that section
    (after the setup cells).
    """),
    md("## 1. Configuration"),
    code("""
    CONFIG = {
        "drive_root": "/content/drive/MyDrive/qrguard",
        "run_models": ["cnn", "bilstm", "distilbert", "bert"],
        "seed": 42,
        "report_fprs": [0.01, 0.02, 0.05],   # thresholds chosen on validation
        "deploy_fpr": 0.02,                  # the threshold qrguard_ml serves
        "throughput_batch": 512,             # GPU batch size for the throughput measurement
        "cnn": {"epochs": 3, "batch_size": 512, "lr": 2e-3, "max_chars": 200, "min_char_count": 5,
                "emb_dim": 64, "filters": 256, "kernel_sizes": [3, 5, 7], "dropout": 0.3, "patience": 1},
        "bilstm": {"epochs": 3, "batch_size": 512, "lr": 2e-3, "max_chars": 200, "min_char_count": 5,
                   "emb_dim": 64, "hidden": 128, "dropout": 0.3, "patience": 1},
        "distilbert": {"hf_name": "distilbert-base-uncased", "epochs": 3, "batch_size": 128, "lr": 5e-5,
                       "weight_decay": 0.01, "max_length": 64, "patience": 1},
        "bert": {"hf_name": "bert-base-uncased", "epochs": 3, "batch_size": 128, "lr": 3e-5,
                 "weight_decay": 0.01, "max_length": 64, "patience": 1},
    }
    """),
    md("## 2. Setup"),
    code("""
    %pip install -q "accelerate>=0.26"
    """),
    code("""
    import glob, json, math, os, random, re, shutil, time
    from pathlib import Path
    from urllib.parse import urlsplit

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import pandas as pd
    import torch
    from sklearn.metrics import (ConfusionMatrixDisplay, RocCurveDisplay, accuracy_score, confusion_matrix,
                                 f1_score, precision_score, recall_score, roc_auc_score, roc_curve)
    from google.colab import drive

    drive.mount("/content/drive")
    ROOT = Path(CONFIG["drive_root"])
    DATA, MODELS, REPORTS = ROOT / "data", ROOT / "models", ROOT / "reports"
    for d in (MODELS, REPORTS / "metrics", REPORTS / "figures", REPORTS / "scores"):
        d.mkdir(parents=True, exist_ok=True)

    def seed_everything(seed):
        random.seed(seed); np.random.seed(seed); torch.manual_seed(seed); torch.cuda.manual_seed_all(seed)

    seed_everything(CONFIG["seed"])
    assert torch.cuda.is_available(), "No GPU: Runtime -> Change runtime type -> GPU"
    DEVICE = torch.device("cuda")
    GPU_NAME = torch.cuda.get_device_name(0)
    BF16 = torch.cuda.is_bf16_supported()
    AMP_DTYPE = torch.bfloat16 if BF16 else torch.float16
    print(GPU_NAME, "| bf16" if BF16 else "| fp16", "| torch", torch.__version__)
    """),
    md("## 3. URL normalisation (copied from `qrguard_ml`, checked against local outputs)"),
    code("_SCHEME_RE = re.compile(r\"^[a-z][a-z0-9+.-]*://\", re.I)\n\n"
         + src(features.normalize_for_model) + "\n\n" + src(transformer.url_to_transformer_text)
         + f"\n\nEXPECTED = {json.dumps(expected, indent=4)}\n"
         + "for url, (norm, text) in EXPECTED.items():\n"
         + "    assert normalize_for_model(url) == norm, (url, normalize_for_model(url), norm)\n"
         + "    assert url_to_transformer_text(normalize_for_model(url)) == text, url\n"
         + "print('normalisation matches qrguard_ml on', len(EXPECTED), 'samples')\n"),
    md("## 4. Data (the processed splits as-is)"),
    code("""
    splits = {name: pd.read_csv(DATA / f"{name}.csv", keep_default_na=False) for name in ("train", "val", "test")}
    fresh_files = sorted(glob.glob(str(DATA / "openphish_*.txt")))
    assert fresh_files, "Upload openphish_<date>.txt to MyDrive/qrguard/data/"
    fresh_urls = sorted({l.strip() for f in fresh_files for l in open(f, encoding="utf-8") if l.strip()})

    TEXT = {name: [normalize_for_model(u) for u in df["url"]] for name, df in splits.items()}
    TEXT["fresh"] = [normalize_for_model(u) for u in fresh_urls]
    Y = {name: df["label"].to_numpy() for name, df in splits.items()}
    for name, df in splits.items():
        print(f"{name:5s} {len(df):7d} rows  malicious share {df['label'].mean():.3f}")
    print("fresh", len(fresh_urls), "OpenPhish URLs from", [Path(f).name for f in fresh_files])
    """),
    md("## 5. Shared threshold and metric code (same as the classical pipeline)"),
    code(src(train_classical.threshold_for_fpr) + "\n\n" + src(train_classical.threshold_entry) + "\n\n"
         + src(evaluate.pct_key) + "\n\n" + src(evaluate.compute_metrics) + "\n\n"
         # Dedent this block on its own: code() cannot, because the cell starts with
         # unindented source, and an indented block here would land inside compute_metrics.
         + textwrap.dedent('''
    DEPLOYED = {"random_forest", "xgboost", "distilbert"}


    def dir_size_mb(path):
        return sum(p.stat().st_size for p in Path(path).rglob("*") if p.is_file()) / 1e6


    def finish(name, family, scores, threshold_entry_, extra, model_dir):
        """Metrics JSON (evaluate.py schema), figures and per-URL scores to Drive."""
        for sub in ("metrics", "figures", "scores"):
            (REPORTS / sub).mkdir(parents=True, exist_ok=True)
        m = compute_metrics(Y["test"], scores["test"], threshold_entry_, scores["fresh"])
        m["val_roc_auc"] = float(roc_auc_score(Y["val"], scores["val"]))
        m["model_size_mb"] = dir_size_mb(model_dir)
        m.update(extra)
        m = {"model": name, "family": family, "deployed_in_app": name in DEPLOYED, **m}
        (REPORTS / "metrics" / f"{name}.json").write_text(json.dumps(m, indent=2, default=float))
        t = m["threshold"]
        ConfusionMatrixDisplay.from_predictions(Y["test"], (scores["test"] >= t).astype(int),
                                                display_labels=["legitimate", "malicious"], cmap="Blues")
        plt.title(f"{name} (threshold {t:.3f})")
        plt.savefig(REPORTS / "figures" / f"{name}_cm.png", dpi=120, bbox_inches="tight"); plt.close("all")
        RocCurveDisplay.from_predictions(Y["test"], scores["test"], name=name)
        plt.plot([0, 1], [0, 1], "k--", lw=0.8)
        plt.savefig(REPORTS / "figures" / f"{name}_roc.png", dpi=120, bbox_inches="tight"); plt.close("all")
        for split in ("val", "test", "fresh"):
            urls = fresh_urls if split == "fresh" else splits[split]["url"]
            label = None if split == "fresh" else Y[split]
            pd.DataFrame({"url": urls, "label": label, "score": scores[split]}).to_csv(
                REPORTS / "scores" / f"{name}_{split}.csv", index=False)
        keys = ("accuracy", "precision", "recall", "f1", "fpr", "roc_auc", "recall_at_fpr_1pct", "recall_at_fpr_2pct",
                "recall_at_fpr_5pct", "fresh_detection_rate", "gpu_throughput_urls_per_s", "model_size_mb")
        print(name, {k: round(m[k], 4) for k in keys if k in m})
        return m
    ''')),
    md("## 6. Character-level models (CNN and BiLSTM)"),
    code((ML / "scripts" / "char_models.py").read_text(encoding="utf-8").split('"""', 2)[2]),
    code('''
    def score_char(model, texts, vocab, max_chars, batch_size):
        model.eval(); out = []
        with torch.no_grad(), torch.autocast("cuda", dtype=AMP_DTYPE):
            for i in range(0, len(texts), batch_size):
                x = encode(texts[i:i + batch_size], vocab, max_chars).to(DEVICE, non_blocking=True)
                out.append(torch.sigmoid(model(x).float()).cpu())
        return torch.cat(out).numpy()


    def run_char(kind):
        cfg = CONFIG[kind]
        seed_everything(CONFIG["seed"])
        vocab = build_vocab(TEXT["train"], cfg["min_char_count"])
        X = encode(TEXT["train"], vocab, cfg["max_chars"])
        y = torch.tensor(Y["train"], dtype=torch.float32)
        model = build_model(kind, len(vocab), cfg).to(DEVICE)
        opt = torch.optim.AdamW(model.parameters(), lr=cfg["lr"])
        loss_fn = torch.nn.BCEWithLogitsLoss()
        best_auc, best_state, bad, epochs_run, t0 = -1.0, None, 0, 0, time.time()
        for epoch in range(cfg["epochs"]):
            model.train(); perm = torch.randperm(len(X)); total = 0.0
            for i in range(0, len(X), cfg["batch_size"]):
                idx = perm[i:i + cfg["batch_size"]]
                xb, yb = X[idx].to(DEVICE, non_blocking=True), y[idx].to(DEVICE, non_blocking=True)
                with torch.autocast("cuda", dtype=AMP_DTYPE):
                    loss = loss_fn(model(xb).float(), yb)
                opt.zero_grad(set_to_none=True); loss.backward(); opt.step(); total += loss.item() * len(idx)
            val_auc = roc_auc_score(Y["val"], score_char(model, TEXT["val"], vocab, cfg["max_chars"], 2048))
            epochs_run = epoch + 1
            print(f"{kind} epoch {epochs_run}: train loss {total / len(X):.4f}, val ROC-AUC {val_auc:.4f}")
            if val_auc > best_auc:
                best_auc, bad = val_auc, 0
                best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
            else:
                bad += 1
                if bad > cfg["patience"]:
                    break
        train_seconds = time.time() - t0
        model.load_state_dict(best_state)
        scores = {s: score_char(model, TEXT[s], vocab, cfg["max_chars"], 2048) for s in ("val", "test", "fresh")}
        entry, _ = threshold_entry(Y["val"], scores["val"], CONFIG["report_fprs"], CONFIG["deploy_fpr"])

        torch.cuda.synchronize(); start = time.time()   # GPU batch throughput, encoding included
        score_char(model, TEXT["test"], vocab, cfg["max_chars"], CONFIG["throughput_batch"])
        torch.cuda.synchronize(); throughput = len(TEXT["test"]) / (time.time() - start)

        out = MODELS / kind
        shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
        torch.save(best_state, out / "model.pt")
        (out / "vocab.json").write_text(json.dumps(vocab))
        (out / "config.json").write_text(json.dumps({"kind": kind, **cfg, "vocab_size": len(vocab),
                                                     "input": "normalize_for_model(url)[:max_chars]"}, indent=2))
        (out / "thresholds.json").write_text(json.dumps(entry, indent=2))
        extra = {"gpu_throughput_urls_per_s": throughput, "gpu_name": GPU_NAME, "train_seconds": train_seconds,
                 "epochs_run": epochs_run, "params": cfg}
        result = finish(kind, "deep_learning", scores, entry, extra, out)
        del model; torch.cuda.empty_cache()
        return result
    '''),
    md("### 6a. Char-CNN"),
    code('if "cnn" in CONFIG["run_models"]:\n    run_char("cnn")'),
    md("### 6b. Char-BiLSTM"),
    code('if "bilstm" in CONFIG["run_models"]:\n    run_char("bilstm")'),
    md("## 7. Transformers (Hugging Face Trainer)"),
    code('''
    from transformers import (AutoModelForSequenceClassification, AutoTokenizer, DataCollatorWithPadding,
                              EarlyStoppingCallback, Trainer, TrainingArguments)

    TF_TEXT = {s: [url_to_transformer_text(t) for t in TEXT[s]] for s in TEXT}


    class Encoded(torch.utils.data.Dataset):
        def __init__(self, enc, labels=None):
            self.enc, self.labels = enc, labels
        def __len__(self):
            return len(self.enc["input_ids"])
        def __getitem__(self, i):
            item = {k: v[i] for k, v in self.enc.items()}
            if self.labels is not None:
                item["labels"] = int(self.labels[i])
            return item


    def choose_max_length(tokenizer, configured):
        sample = random.Random(CONFIG["seed"]).sample(TF_TEXT["train"], min(20000, len(TF_TEXT["train"])))
        lengths = np.array([len(ids) for ids in tokenizer(sample, truncation=False)["input_ids"]])
        truncated = float((lengths > configured).mean())
        print(f"token lengths: median {np.median(lengths):.0f}, p95 {np.percentile(lengths, 95):.0f}, "
              f"max {lengths.max()}; {truncated:.1%} truncated at {configured}")
        if truncated <= 0.05:
            return configured, truncated
        chosen = int(min(256, math.ceil(np.percentile(lengths, 95) / 8) * 8))
        print(f"more than 5% truncated -> max_length {chosen}")
        return chosen, float((lengths > chosen).mean())


    def run_transformer(name):
        cfg = CONFIG[name]
        seed_everything(CONFIG["seed"])
        tokenizer = AutoTokenizer.from_pretrained(cfg["hf_name"])
        max_length, truncated = choose_max_length(tokenizer, cfg["max_length"])
        enc = {s: tokenizer(TF_TEXT[s], truncation=True, max_length=max_length) for s in TF_TEXT}
        data = {s: Encoded(enc[s], Y.get(s)) for s in enc}
        model = AutoModelForSequenceClassification.from_pretrained(
            cfg["hf_name"], num_labels=2, id2label={0: "legitimate", 1: "malicious"},
            label2id={"legitimate": 0, "malicious": 1})

        def metrics_fn(pred):
            logits = torch.tensor(pred.predictions, dtype=torch.float32)
            return {"roc_auc": roc_auc_score(pred.label_ids, torch.softmax(logits, -1)[:, 1].numpy())}

        # transformers 5.x removed warmup_ratio: warm up for ~6% of all optimizer steps.
        total_steps = math.ceil(len(data["train"]) / cfg["batch_size"]) * cfg["epochs"]
        warmup_steps = int(0.06 * total_steps)
        args = TrainingArguments(
            output_dir=f"/content/runs/{name}", eval_strategy="epoch", save_strategy="epoch",
            load_best_model_at_end=True, metric_for_best_model="roc_auc", greater_is_better=True,
            num_train_epochs=cfg["epochs"], per_device_train_batch_size=cfg["batch_size"],
            per_device_eval_batch_size=cfg["batch_size"] * 2, learning_rate=cfg["lr"],
            weight_decay=cfg["weight_decay"], warmup_steps=warmup_steps, bf16=BF16, fp16=not BF16,
            logging_steps=200, save_total_limit=1, report_to="none", seed=CONFIG["seed"],
            dataloader_num_workers=2)
        trainer = Trainer(model=model, args=args, train_dataset=data["train"], eval_dataset=data["val"],
                          processing_class=tokenizer, data_collator=DataCollatorWithPadding(tokenizer),
                          compute_metrics=metrics_fn,
                          callbacks=[EarlyStoppingCallback(early_stopping_patience=cfg["patience"])])
        t0 = time.time(); trainer.train(); train_seconds = time.time() - t0

        def scores_for(split):
            logits = torch.tensor(trainer.predict(data[split]).predictions, dtype=torch.float32)
            return torch.softmax(logits, -1)[:, 1].numpy()

        scores = {s: scores_for(s) for s in ("val", "test", "fresh")}
        entry, _ = threshold_entry(Y["val"], scores["val"], CONFIG["report_fprs"], CONFIG["deploy_fpr"])

        model = trainer.model.eval()   # GPU batch throughput, tokenisation included
        texts, bs = TF_TEXT["test"], CONFIG["throughput_batch"]
        torch.cuda.synchronize(); start = time.time()
        with torch.no_grad(), torch.autocast("cuda", dtype=AMP_DTYPE):
            for i in range(0, len(texts), bs):
                batch = tokenizer(texts[i:i + bs], truncation=True, max_length=max_length, padding=True,
                                  return_tensors="pt").to(DEVICE)
                torch.softmax(model(**batch).logits.float(), -1)
        torch.cuda.synchronize(); throughput = len(texts) / (time.time() - start)

        out = MODELS / name
        shutil.rmtree(out, ignore_errors=True); out.mkdir(parents=True)
        trainer.save_model(str(out)); tokenizer.save_pretrained(str(out))
        (out / "thresholds.json").write_text(json.dumps(entry, indent=2))
        (out / "qrguard_config.json").write_text(json.dumps({
            "max_length": max_length, "base_model": cfg["hf_name"], "label_1": "malicious",
            "input": "url_to_transformer_text(normalize_for_model(url))"}, indent=2))
        extra = {"gpu_throughput_urls_per_s": throughput, "gpu_name": GPU_NAME, "train_seconds": train_seconds,
                 "epochs_run": float(trainer.state.epoch or 0), "max_length": max_length,
                 "share_truncated": truncated, "params": {**cfg, "max_length": max_length}}
        result = finish(name, "transformer", scores, entry, extra, out)
        del trainer, model; torch.cuda.empty_cache()
        shutil.rmtree(f"/content/runs/{name}", ignore_errors=True)
        return result
    '''),
    md("### 7a. DistilBERT (deployed in the app)"),
    code('if "distilbert" in CONFIG["run_models"]:\n    run_transformer("distilbert")'),
    md("### 7b. BERT (comparison only)"),
    code('if "bert" in CONFIG["run_models"]:\n    run_transformer("bert")'),
    md("## 8. Comparison"),
    code('''
    rows = [json.loads(p.read_text()) for p in sorted((REPORTS / "metrics").glob("*.json"))]
    cols = ["model", "family", "accuracy", "precision", "recall", "f1", "fpr", "roc_auc", "recall_at_fpr_1pct",
            "recall_at_fpr_2pct", "recall_at_fpr_5pct", "fresh_detection_rate", "gpu_throughput_urls_per_s",
            "model_size_mb"]
    table = pd.DataFrame(rows).reindex(columns=cols).sort_values("roc_auc", ascending=False)
    pd.set_option("display.width", 250)
    print(table.round(4).to_string(index=False))
    print("CPU single-URL latency is measured locally by ml/scripts/import_colab_results.py.")
    '''),
    md("## 9. Versions to pin locally (`ml/requirements-transformer.txt`)"),
    code('''
    !pip freeze | grep -iE "^(torch|transformers|tokenizers|accelerate|safetensors)=="
    '''),
]

def _cell_python(cell) -> str:
    """Code cell source with IPython magics / shell lines (%pip, !pip) replaced by `pass`."""
    lines = "".join(cell["source"]).splitlines()
    return "\n".join("pass" if line.lstrip().startswith(("%", "!")) else line for line in lines)


def _top_level_names(tree) -> set:
    """Names a cell defines at module level (what later cells can rely on)."""
    names = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in node.names)
        else:  # assignments, for/with/if/try blocks at module level
            for sub in ast.walk(node):
                if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                    names.add(sub.id)
                elif isinstance(sub, (ast.FunctionDef, ast.ClassDef)):
                    names.add(sub.name)
                elif isinstance(sub, (ast.Import, ast.ImportFrom)):
                    names.update((a.asname or a.name).split(".")[0] for a in sub.names)
    return names


def _bound_anywhere(tree) -> set:
    """Every name bound anywhere in a cell, including inside functions (locals, params)."""
    names = set()
    for sub in ast.walk(tree):
        if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
            names.add(sub.id)
        elif isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(sub.name)
        elif isinstance(sub, ast.arg):
            names.add(sub.arg)
        elif isinstance(sub, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in sub.names)
        elif isinstance(sub, ast.ExceptHandler) and sub.name:
            names.add(sub.name)
    return names


def check_notebook(cells) -> None:
    """Fail the build on the bug classes seen on Colab.

    * every code cell must parse;
    * a function called in a cell must be a builtin, bound in that same cell, or
      defined at module top level in an EARLIER cell (catches a helper that ended up
      nested inside another function, as `finish` once did);
    * no Trainer(tokenizer=...) and no TrainingArguments(warmup_ratio=...) (transformers 5.x).
    """
    import builtins

    defined, problems = set(dir(builtins)), []
    for index, cell in enumerate(c for c in cells if c["cell_type"] == "code"):
        tree = ast.parse(_cell_python(cell), filename=f"<code cell {index}>")
        local = _bound_anywhere(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            if isinstance(node.func, ast.Name) and node.func.id not in defined | local:
                problems.append(f"code cell {index}, line {node.lineno}: {node.func.id}() is not defined at "
                                f"top level in an earlier cell")
            callee = node.func.id if isinstance(node.func, ast.Name) else None
            keywords = {k.arg for k in node.keywords}
            if callee == "Trainer" and "tokenizer" in keywords:
                problems.append(f"code cell {index}: Trainer(tokenizer=...) -> use processing_class=")
            if callee == "TrainingArguments" and "warmup_ratio" in keywords:
                problems.append(f"code cell {index}: TrainingArguments(warmup_ratio=...) was removed in 5.x")
        defined |= _top_level_names(tree)
    if problems:
        raise SystemExit("Notebook check failed:\n  " + "\n  ".join(problems))
    print(f"notebook check passed ({sum(c['cell_type'] == 'code' for c in cells)} code cells)")


check_notebook(cells)
notebook = {"cells": cells, "metadata": {
    "accelerator": "GPU", "colab": {"provenance": [], "gpuType": "L4"},
    "kernelspec": {"display_name": "Python 3", "name": "python3"}, "language_info": {"name": "python"}},
    "nbformat": 4, "nbformat_minor": 5}
for i, cell in enumerate(notebook["cells"]):
    cell["id"] = f"cell-{i:02d}"
target = Path(__file__).with_name("train_deep_models.ipynb")
target.write_text(json.dumps(notebook, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(f"wrote {target} ({len(cells)} cells)")
