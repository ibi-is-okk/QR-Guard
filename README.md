# QRGuard

QRGuard is one integrated, mobile-first QR security application. The React client scans QR codes or accepts QR images; one FastAPI service identifies the payload, safely analyzes URLs, consults threat-intelligence providers, and imports the ML package directly. Wi-Fi and contact QR payloads are identified and displayed but are never sent to URL phishing classification. Payment QR processing is deliberately excluded.

## Repository ownership

- `frontend/` — Member 1. React UI, camera/image scanning, model-selection controls and report presentation. Preserve the documented API contract.
- `backend/` — Member 2. FastAPI, payload parsing, URL safety, provider integrations, risk aggregation and API tests.
- `ml/` — Member 3. Dataset preparation, URL features, URL-specific Transformer text serialization, Random Forest/XGBoost/DistilBERT training, evaluation and reusable inference package.
- `docs/API_CONTRACT.md` and `docs/ARCHITECTURE.md` are shared files. Changes require agreement from all members.

## Requirements

- Python 3.11+ (the backend requirements also install and run on Python 3.13; use `py -3.13` below if 3.11 is not installed).
- Node.js 20+.
- A modern browser. Camera access requires `localhost` or HTTPS.
- Optional provider credentials for live Google Safe Browsing and URLhaus checks.
- Optional PyTorch/Transformers installation for DistilBERT training and inference.

## Run locally (Windows PowerShell)

### 1. Backend

Run from the repository root:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
Copy-Item backend\.env.example backend\.env
uvicorn app.main:app --app-dir backend --reload
```

API: `http://127.0.0.1:8000`; docs: `http://127.0.0.1:8000/docs`.

### 2. Frontend (new terminal)

```powershell
cd QRGuard\frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open `http://localhost:5173`. The Vite dev server proxies `/api` to FastAPI. If port 5173 is already taken, Vite picks the next free port (for example 5174) and prints it; the proxy works the same.

To try it on a phone, open the `Network` URL Vite prints while on the same Wi-Fi. Live camera scanning needs `localhost` or HTTPS, so use **Upload image** on the phone.

### 3. Train the traditional ML models

Prepare `ml/data/urls.csv` with `url,label` columns (`0` = legitimate, `1` = malicious), then run from the repository root:

```powershell
python .\ml\scripts\train.py --input .\ml\data\urls.csv --url-column url --label-column label
```

This trains Random Forest and XGBoost using the same hostname-disjoint holdout and saves independent model artifacts plus evaluation metrics under `ml/models/`.

### 4. Also train DistilBERT (optional, GPU recommended)

Install the optional dependencies:

```powershell
pip install -r ml\requirements-transformer.txt
```

Then enable Transformer fine-tuning:

```powershell
python .\ml\scripts\train.py --input .\ml\data\urls.csv --url-column url --label-column label --train-transformer
```

The first training run downloads `distilbert-base-uncased` from Hugging Face unless it is already cached. A CUDA GPU is recommended; CPU training is possible but can be slow. See `ml/README.md` for URL-aware tokenization, dataset sources, leakage controls, artifact names and evaluation details. The repository includes the training and inference code, not a pre-trained QRGuard DistilBERT artifact or a labelled dataset.

## Model switches and scan speed

The **Settings** tab includes independent switches for Random Forest, XGBoost and DistilBERT, and marks any model whose artifact is not installed. All are enabled by default and the selection is remembered in browser local storage. Turn off any model to skip its local inference. Turning off DistilBERT generally gives the largest local inference-time reduction on CPU. Disabling models does not disable URL resolution or the configured OpenPhish, URLhaus and Google Safe Browsing checks, so total scan time may still depend on network services.

If a selected model's artifact or runtime dependency is missing, that model reports `unavailable`. A model switched off by the user reports `disabled`. Neither is treated as a benign prediction. If every model is disabled, QRGuard can still report Safe only when URL resolution and all configured intelligence checks complete cleanly; the report explicitly says the assessment did not use ML.

## Frontend

- Three views: **Scan**, **History** and **Settings**. Phones get a bottom tab bar; from 768px wide it becomes a sidebar. Scan reports open as a sheet.
- Appearance follows the device's light/dark setting by default; an explicit choice in Settings is remembered.
- Browser local storage keys: `qrguard.scan-history.v1` (last 100 scans), `qrguard.model-selection.v1` (model switches) and `qrguard.theme.v1` (theme choice; absent means follow the system).
- Styles live in `frontend/src/styles/` (`tokens.css` holds the colours, type scale and spacing). Animation uses the `motion` library and respects the system reduced-motion setting.

## Provider configuration

Set keys in `backend/.env`:

- Google Safe Browsing: create an API key in Google Cloud and enable the Safe Browsing API. Set `GOOGLE_SAFE_BROWSING_API_KEY`.
- URLhaus: obtain an Auth-Key from abuse.ch and set `URLHAUS_AUTH_KEY`.
- OpenPhish: the community feed is fetched from `OPENPHISH_FEED_URL`; availability may vary.

Missing keys, network failures and rate limits are reported as `unavailable`, never as a clean result. Provider status endpoints report configuration and local model artifacts; they do not assert live service health.

## Tests

From the repository root with the backend virtual environment active:

```powershell
pip install -r backend\requirements-dev.txt
$env:PYTHONPATH = "backend;ml\src"
pytest backend\tests -q
```

Frontend checks:

```powershell
cd frontend
npm install
npm run build
```

The backend tests mock remote providers. They verify API/model-switch integration, payload routing, risk precedence and URL safety checks. A passing mocked test does not prove a live provider is reachable. DistilBERT model quality and runtime require training on an appropriately labelled dataset and evaluating the resulting artifacts.

## Security notes

- Scanned destinations are never opened automatically.
- URL resolution uses bounded redirects, timeouts, response-size limits, HTTP(S)-only destinations, and private/reserved-IP checks before each hop.
- The resolver does not fetch page bodies; it uses HEAD and a bounded GET fallback only when needed.
- DNS rebinding and infrastructure-level egress risks cannot be eliminated by application checks alone. Run behind outbound network controls in production.
- This is a defensive screening aid, not a guarantee that a URL is safe. A Safe verdict means only that no threat was detected by the checks available at scan time.
- Do not expose this development server directly to the public internet. Add production rate limiting, logging policy, secret management and deployment-specific egress restrictions before deployment.
