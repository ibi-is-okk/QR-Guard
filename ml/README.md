# QRGuard ML (`qrguard_ml`)

The URL-classification part of QRGuard. When the app scans a QR code that contains a URL,
the backend calls `qrguard_ml.predict_url()` in-process. Up to three models score the URL:

| Slot | Model | Input |
|---|---|---|
| `random_forest` | Random Forest | 49 hand-crafted URL features (`features.py`; `has_https` is computed but excluded) |
| `xgboost` | XGBoost | the same features |
| `distilbert` | DistilBERT, fine-tuned | URL text, tokenised so its structure is kept (`transformer.py`) |

If any selected model flags the URL, the scan's ML result is "malicious". A known-good
domain layer (the allowlist, see below) then overrides the prediction for very popular
domains that are not user-content platforms.

Five more models (Logistic Regression, char n-gram TF-IDF + LR, char CNN, char BiLSTM and
BERT) are trained for comparison only and are never served. The results and the reasoning
are in [`docs/ML_REPORT.md`](../docs/ML_REPORT.md).

## Setup

Python 3.13, from the repository root:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ./ml                      # inference: numpy, scikit-learn, xgboost, tldextract
pip install -r ml/requirements-train.txt # pipeline: pandas, mlflow, dvc, matplotlib, kaggle ...
```

DistilBERT inference needs PyTorch and transformers (versions pinned to the Colab run):

```powershell
pip install "torch>=2.14,<2.16" --index-url https://download.pytorch.org/whl/cpu
pip install -r ml/requirements-transformer.txt
```

Without them, the `distilbert` slot reports `unavailable` and the other two still work.
`backend/requirements.txt` already installs this package with `-e ./ml`.

## Getting data and models (DVC)

Datasets, trained models and per-URL scores are not in git. They are versioned with
[DVC](https://dvc.org) and stored in the shared DVC remote (`localstore`, configured in
`.dvc/config`). From `ml/`:

```powershell
dvc pull          # data/raw, data/processed, data/fresh, data/allowlist, models/, score CSVs
```

Small results (metrics JSON, figures, `reports/comparison.csv`) are committed to git so they
can be read on GitHub without DVC.

## Reproducing

The pipeline is defined in `dvc.yaml`, and its settings live in `params.yaml`. From `ml/`, with the venv
active:

```powershell
dvc repro         # re-runs only the stages whose inputs changed
dvc status        # what is out of date
dvc metrics show  # all metrics JSON
```

| Stage | Script | What it does |
|---|---|---|
| `download` | `download_data.py` | Kaggle malicious URLs, PhiUSIIL (SHA-256 checked), PhishTank online-valid |
| `prepare` | `prepare.py` | cleaning, shortcut controls, hostname-disjoint 70/15/15 split |
| `train_classical` | `train_classical.py` | LR, RF, XGBoost, char n-gram LR; thresholds at 1/2/5% FPR on validation |
| `evaluate` | `evaluate.py` | test metrics, fresh OpenPhish detection, CPU latency, MLflow runs |
| `compare` | `compare.py` | `reports/comparison.csv` and the three comparison figures |
| `allowlist` | `build_allowlist.py` | downloads the pinned Tranco list, writes `models/allowlist.json` |
| `evaluate_allowlist` | `evaluate_allowlist.py` | deployed models with vs without the allowlist |

The fresh OpenPhish snapshot (`data/fresh/openphish_<date>.txt`, from
`fetch_openphish_fresh.py`) is a held-out test of recent phishing. It is removed from
training data and is never used for training, validation or threshold choice.

### Deep learning and transformer models (Google Colab)

CNN, BiLSTM, DistilBERT and BERT are trained on a GPU in Colab, on the same splits:

1. `python ml/notebooks/build_notebook.py` regenerates `ml/notebooks/train_deep_models.ipynb`.
   It embeds the repo's own normalisation, threshold and metric code, and checks the notebook.
2. Upload `data/processed/{train,val,test}.csv` and `data/fresh/openphish_<date>.txt` to
   `MyDrive/qrguard/data/`. Open the notebook in Colab with a GPU runtime (an L4 was used) and run all cells.
3. Download `MyDrive/qrguard/models` and `MyDrive/qrguard/reports`, then import them:

```powershell
python scripts/import_colab_results.py --models-dir <download>/models --reports-dir <download>/reports
dvc add models/distilbert models/bert models/cnn models/bilstm reports/colab/scores
dvc repro compare
dvc push
```

The import re-scores 500 test URLs locally and checks that they match the Colab scores. It also
measures CPU latency on the same 1,000 URLs as the classical models, and logs each model to MLflow.

## Experiment tracking (MLflow)

Every evaluation is an MLflow run in the experiment `qrguard-url-classification`, stored in
`ml/mlflow.db` (local only, not committed). From `ml/`:

```powershell
mlflow ui --backend-store-uri sqlite:///mlflow.db --port 5000
```

Then open http://127.0.0.1:5000.

## Folder structure

```
ml/
  src/qrguard_ml/      the installable package used by the backend
    predict.py           predict_url(), get_model_status()
    features.py          URL normalisation and the hand-crafted features
    transformer.py       DistilBERT loading and URL-to-text tokenisation
    allowlist.py         known-good domain layer (Tranco + user-content exclusions)
    paths.py             model directory (env QRGUARD_MODEL_DIR overrides ml/models)
  scripts/             pipeline stages (see the table above) and shared helpers
  notebooks/           Colab notebook and its generator
  data/                raw, processed, fresh and allowlist data (DVC)
  models/              trained artifacts, thresholds.json, allowlist.json (DVC)
  reports/             metrics/, figures/, colab/, comparison.csv (git); scores/ (DVC)
  dvc.yaml, dvc.lock, params.yaml
```

## The `predict_url` contract

```python
from qrguard_ml import predict_url, get_model_status

result = predict_url("https://example.com/login",
                     {"random_forest": True, "xgboost": True, "distilbert": True})
```

```python
{
  "status": "available",          # available | partial | unavailable | disabled
  "prediction": "legitimate",     # "malicious" if any completed model says so; None if none ran
  "score": 0.42,                  # highest raw P(malicious) among completed models, 0-1
  "model": "Random Forest, XGBoost, DistilBERT",
  "requested_models": {"random_forest": True, "xgboost": True, "distilbert": True},
  "enabled_models": ["random_forest", "xgboost", "distilbert"],
  "models": {
    "random_forest": {"status": "available", "prediction": "legitimate", "score": 0.42,
                      "model": "Random Forest",
                      "detail": "Random Forest: 42% malicious probability (flags at 79%)."},
    "xgboost":    {...},
    "distilbert": {...}
  }
}
```

- A per-model `status` is one of `available`, `unavailable` (artifact missing or the model failed)
  or `disabled` (switched off for this scan).
- Each model flags at its own threshold. The threshold is chosen on validation data so that
  the false-positive rate is at most 2%, and it is stored in `models/thresholds.json` and
  `models/distilbert/thresholds.json`.
- `get_model_status()` returns, for each slot, `{available, model, detail}`, which the backend's health check reads.

## Allowlist (known-good domains)

The models judge only the URL string, so they cannot see that `github.com/login` is GitHub's real
sign-in page. Login-style paths look like phishing. The allowlist adds reputation:

- **Source.** The [Tranco](https://tranco-list.eu) top 10,000 registered domains (list `648JX`,
  created 2026-11-29). It is downloaded by the `allowlist` stage to
  `data/allowlist/tranco_top10k.txt`. The list ID is pinned, so the result is reproducible.
- **Rule.** A URL is trusted only if all of these hold:
  - its registered domain (eTLD+1) is in the list;
  - its host is not a user-content platform (`EXCLUDED_HOSTS` in `allowlist.py`: Google Docs, Forms and
    Drive, SharePoint and OneDrive, Pages/Workers/Vercel/Netlify/GitHub Pages, S3/CloudFront, website
    builders, file sharing, form builders, URL shorteners and QR redirectors, among others);
  - it has no embedded URL (the open-redirect pattern such as `google.com/url?q=...`), no
    `user@host` part, and is not an IP address.
- **Effect.** Every completed model result is reported as `"legitimate"`. The raw `score` is kept,
  and `detail` explains why, e.g. *"Trusted domain github.com (Tranco top 10,000, rank 34); raw
  DistilBERT score 0.98 (the model alone would have flagged it)."* The result shape is unchanged.
- **Offline.** Registered domains are parsed with `tldextract`'s bundled Public Suffix List
  snapshot, so scans make no network calls.
- **Configuration.** In `params.yaml` under `allowlist:`, `enabled` (true/false), `top_n` and
  `tranco_list_id`. Run `dvc repro allowlist` after changing them. Deleting `models/allowlist.json`
  also turns the layer off.

The measured trade-off (false positives removed vs phishing on trusted domains missed) is in
`reports/metrics/allowlist_effect.json` and in the report.
