# QRGuard - Intelligent QR Code Security Scanner

QRGuard is a university final-year project and portfolio application for assessing URLs embedded in QR codes. A React client decodes QR content from a camera or uploaded image, and a FastAPI backend resolves URL redirects, applies SSRF protections, checks configured threat-intelligence providers, and combines local machine-learning predictions with URL risk aggregation.

> QRGuard is a defensive screening aid, not a guarantee that a destination is safe. A safe verdict means that the checks which completed found no detected threat at scan time.

## Table of Contents

1. [Overview](#2-overview)
2. [Key Features](#3-key-features)
3. [How QRGuard Works](#4-how-qrguard-works)
4. [System Architecture](#5-system-architecture)
5. [Machine Learning Models](#6-machine-learning-models)
6. [Threat Intelligence](#7-threat-intelligence)
7. [Technology Stack](#8-technology-stack)
8. [Project Structure](#9-project-structure)
9. [Installation and Setup](#10-installation-and-setup)
10. [API Documentation](#11-api-documentation)
11. [Security Considerations](#12-security-considerations)
12. [Screenshots](#13-screenshots)
13. [Security Analysis and Evaluation](#14-security-analysis-and-evaluation)
14. [Limitations and Future Improvements](#15-limitations-and-future-improvements)
15. [License](#16-license)

## 2. Overview

QR codes hide their payload from users. This makes "quishing" possible: an attacker can place a link behind an ordinary-looking QR code in an email, poster, parcel, payment screen or physical location. Redirect services can further hide the final destination, and a link that appears legitimate in the QR payload may lead elsewhere.

QRGuard addresses this problem by:

- decoding a QR image locally in the browser;
- identifying the payload as HTTP(S), Wi-Fi, contact or unsupported;
- validating and resolving URL redirects on the server;
- rejecting private, local, reserved or otherwise unsafe destinations;
- checking the resolved URL against available threat-intelligence services;
- running selected local ML classifiers on the resolved URL; and
- producing a report that separates confirmed threats, warnings, unavailable checks and benign predictions.

The deployed URL classifiers are Random Forest, XGBoost and DistilBERT. Wi-Fi and vCard/MECARD payloads are identified and displayed but are not sent to URL classification.

## 3. Key Features

- **Camera and image scanning:** the React frontend uses `html5-qrcode` for live camera decoding and uploaded QR images up to 10 MB.
- **Payload classification:** the backend recognises absolute HTTP(S) URLs, Wi-Fi QR payloads and contact QR payloads. Other text is reported as unsupported.
- **URL validation:** credentials, non-HTTP(S) schemes and malformed hostnames are rejected.
- **Redirect resolution:** the resolver follows bounded redirects and inspects each destination, rather than trusting the original QR URL alone.
- **SSRF protection:** every hop is checked for private, loopback, link-local, multicast, reserved and unspecified IP destinations. Redirects are limited and network operations have timeouts.
- **Threat intelligence:** OpenPhish uses a cached community feed; URLhaus uses its Auth-Key API; Google Safe Browsing uses a configured API key.
- **Selectable ML:** Random Forest, XGBoost and DistilBERT can be enabled or disabled independently.
- **Known-good domain handling:** the ML package applies a Tranco-based allowlist for selected popular registered domains, excluding user-content platforms and other ambiguous hosts.
- **Combined risk report:** confirmed active threat matches produce `dangerous`; malicious ML predictions produce `suspicious`; clean and complete checks can produce `safe`; incomplete or ambiguous evidence produces `unknown`.
- **Report details:** the frontend shows payload data, redirect hops, provider statuses, per-model predictions, reasons and a risk score where applicable.
- **History and settings:** scan history, model selection and theme preferences are stored in browser local storage.

## 4. How QRGuard Works

```mermaid
flowchart LR
    A[QR Code] --> B[Browser QR decoding]
    B --> C[Payload extraction]
    C --> D{Supported payload?}
    D -->|Wi-Fi or contact| E[Identify locally]
    D -->|HTTP or HTTPS URL| F[URL validation]
    D -->|Other text| G[Unsupported payload]
    F --> H[Bounded redirect resolution]
    H --> I[Private and local IP checks]
    I -->|Blocked| J[SSRF-blocked result]
    I -->|Public destination| K[Threat intelligence]
    K --> L[Selected ML inference]
    L --> M[Risk aggregation]
    J --> M
    E --> N[Not applicable report]
    G --> O[Unsupported report]
    M --> P[Security report]
```

1. **QR decoding:** `html5-qrcode` decodes a camera frame or uploaded image in the browser.
2. **Payload extraction:** the backend identifies URL, Wi-Fi and contact formats.
3. **URL validation:** credentials and unsupported schemes are rejected.
4. **Redirect resolution:** the server follows up to the configured redirect limit and uses a bounded response size.
5. **SSRF protection:** each current and redirect destination is checked before the request is made.
6. **Threat intelligence:** OpenPhish, URLhaus and Google Safe Browsing are queried where configured.
7. **ML prediction:** selected models run locally on the resolved URL.
8. **Risk assessment:** the backend prioritises confirmed matches and combines warning, availability and ML evidence.
9. **Security report:** the frontend presents the verdict and supporting evidence.

## 5. System Architecture

```mermaid
flowchart TB
    subgraph Frontend[React frontend]
        Scanner[Camera and image scanner]
        UI[Scan, History and Settings views]
        Report[Security report]
    end

    subgraph Backend[FastAPI backend]
        API[API routes]
        Payload[Payload parser]
        Resolver[URL resolver and SSRF checks]
        Intel[Threat-intelligence module]
        Risk[Risk assessment]
    end

    subgraph ML[In-process ML package]
        RF[Random Forest]
        XGB[XGBoost]
        BERT[DistilBERT]
    end

    Scanner --> API
    UI --> API
    API --> Payload
    Payload --> Resolver
    Resolver --> Intel
    Intel --> Risk
    Resolver --> BERT
    Resolver --> RF
    Resolver --> XGB
    RF --> Risk
    XGB --> Risk
    BERT --> Risk
    Risk --> Report
```

- **React frontend:** provides scanning, model selection, history, themes and report presentation.
- **FastAPI backend:** validates requests, routes payload types and exposes health, provider and scan endpoints.
- **URL resolver:** follows redirects, checks response limits and blocks unsafe hosts.
- **Threat-intelligence module:** calls external providers and normalises their results to `match`, `clean`, `historical`, `uncertain` or `unavailable`.
- **ML package:** loads and caches local artifacts and exposes `predict_url()` and `get_model_status()`.
- **Risk module:** applies confirmed-threat precedence and combines warning and unavailable evidence.
- **Configuration:** Pydantic settings read `backend/.env`; the frontend optionally reads `VITE_API_BASE_URL`.

## 6. Machine Learning Models

All three deployed models receive the resolved URL. The ML package normalises the URL before inference, removing the scheme and leading `www.` and lower-casing the text.

### Random Forest

The Random Forest classifier uses 49 hand-crafted URL features, including URL and host length, character counts, subdomain depth, entropy, risky TLD indicators, suspicious words, shortener indicators, IP/port indicators and brand-lookalike flags. It loads `ml/models/rf.joblib` and uses its deployed threshold from `ml/models/thresholds.json`.

### XGBoost

XGBoost uses the same 49 hand-crafted features and loads `ml/models/xgb.json`. It uses a model-specific deployed threshold from `ml/models/thresholds.json`. Both classical artifacts are cached after their first load.

### DistilBERT

DistilBERT uses a structured text representation instead of hand-crafted features. The URL is converted to labels such as `scheme`, `host`, `path` and `query`, then tokenised by a saved Hugging Face tokenizer. The implementation loads `ml/models/distilbert/`, including `config.json`, `thresholds.json` and model weights. It is available only when PyTorch and Transformers are installed and the artifact is present.

For each completed model, a malicious probability is compared with that model's deployed threshold. If at least one completed model predicts malicious, the aggregate ML prediction is `malicious`. The aggregate risk still applies the known-good domain allowlist and is not a sole verdict.

No accuracy, precision, recall or detection-rate values are claimed here; the repository's ML report and metrics files are the source for formal experiment values.

## 7. Threat Intelligence

### OpenPhish

OpenPhish is checked by downloading the configured community feed and comparing exact resolved URLs. A successful feed download is cached for 15 minutes. A feed request failure or invalid/empty feed produces `unavailable`; it is never converted to `clean`.

### URLhaus

URLhaus requires `URLHAUS_AUTH_KEY`. `no_results` is reported as `clean`. An active `online` record is `match`, an `offline` record is `historical`, and an unknown status is `uncertain`. Missing configuration, network failures or unrecognised responses produce `unavailable`.

### Google Safe Browsing

Google Safe Browsing requires `GOOGLE_SAFE_BROWSING_API_KEY`. A returned threat match is `match`; an empty match response is `clean`. Missing configuration, API or network failures produce `unavailable`.

Clean provider results do not guarantee safety. Feeds can be stale, incomplete or unavailable, and a URL not currently listed may be newly created or otherwise unknown.

## 8. Technology Stack

| Area | Technology |
|---|---|
| Frontend | React 18, Vite 5, `html5-qrcode`, Motion, Lucide React |
| Backend | Python, FastAPI, Pydantic/Pydantic Settings, HTTPX, Uvicorn |
| URL and security | `urllib`, `ipaddress`, `socket`, HTTPX redirect control and timeout/size limits |
| Traditional ML | scikit-learn, XGBoost, Joblib |
| Transformer ML | PyTorch, Hugging Face Transformers, Safetensors |
| Package/data tooling | DVC, setuptools, MLflow for model evaluation tooling |
| Testing | pytest, pytest-asyncio, FastAPI TestClient |
| Frontend build | npm |

## 9. Project Structure

```text
QRGuard/
  README.md
  .dvc/                     DVC configuration
  .dvcignore
  .gitignore
  backend/
    app/
      main.py               API routes and scan orchestration
      config.py             environment-backed settings
      payloads.py           QR payload parsing and URL normalisation
      resolver.py           redirect and SSRF resolution
      intel.py              threat-intelligence providers
      risk.py               combined risk assessment
    tests/                  backend API, payload, resolver, ML and risk tests
    requirements.txt
    requirements-dev.txt
  frontend/
    src/
      components/           scanner, report, navigation and UI components
      views/                Scan, History and Settings views
      lib/api.js            frontend API client
      styles/               design tokens and component styles
    package.json
    package-lock.json
    vite.config.js
  ml/
    src/qrguard_ml/         installable inference package
    scripts/                data and training pipeline scripts
    notebooks/              Colab deep-model training notebook and generator
    data/                   datasets managed with DVC pointers
    models/                 trained artifacts and DVC pointers
    reports/                metrics, figures and comparison data
    dvc.yaml
    dvc.lock
    params.yaml
    README.md
  docs/
    ML_MODEL_SELECTION.md
    ML_REPORT.md
    screenshots/             screenshot capture instructions/placeholders
```

Generated directories such as `.venv`, `node_modules`, `dist`, `.dvc/cache`, Python caches and MLflow runs are not source.

## 10. Installation and Setup

### Prerequisites

- Git
- Python 3.11 or newer. The existing ML environment uses pinned versions and is intended for Python 3.11+; Python 3.13 is documented by the repository.
- Node.js 20 or newer and npm
- DVC only if downloading or reproducing Datasets and model artifacts
- Optional provider credentials for live URLhaus and Google Safe Browsing checks
- Optional PyTorch and Transformers for DistilBERT

### 10.1 Clone

```powershell
git clone <repository-url>
cd QRGuard
```

### 10.2 Create the Python environment

Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r backend\requirements.txt
```

Linux/macOS:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
```

`backend/requirements.txt` installs the local `ml` package through `-e ./ml`, so Random Forest and XGBoost dependencies are included.

### 10.3 Install optional ML dependencies

The traditional model dependencies are installed by the backend requirements. To enable DistilBERT:

```powershell
python -m pip install "torch>=2.14,<2.16" --index-url https://download.pytorch.org/whl/cpu
python -m pip install -r ml\requirements-transformer.txt
```

For training or DVC data pipelines, additionally install:

```powershell
python -m pip install -r ml\requirements-train.txt
```

### 10.4 Configure DVC and model artifacts

The repository tracks DVC metadata; datasets and model directories are not intended to be restored by ordinary Git cloning. To list or download configured data:

```powershell
cd ml
dvc pull
cd ..
```

The project defines a shared DVC Google Drive remote. DVC credentials are managed outside Git; do not commit authentication tokens or a populated `.dvc/config.local`. To reproduce the training pipeline from `ml/`:

```powershell
dvc repro
dvc status
```

Verify:

- `ml/models/rf.joblib`
- `ml/models/xgb.json`
- `ml/models/thresholds.json`
- `ml/models/feature_names.json`
- `ml/models/distilbert/` if DistilBERT is required

The three deployed model slots report unavailable if their artifacts or runtime dependencies are missing.

### 10.5 Backend environment

Create `backend/.env` from the safe template:

```powershell
Copy-Item backend\.env.example backend\.env
```

```dotenv
GOOGLE_SAFE_BROWSING_API_KEY=
OPENPHISH_FEED_URL=https://openphish.com/feed.txt
URLHAUS_AUTH_KEY=
CORS_ORIGINS=http://localhost:5173
REQUEST_TIMEOUT_SECONDS=5
MAX_REDIRECTS=5
MAX_RESPONSE_BYTES=1048576
```

| Variable | Purpose |
|---|---|
| `GOOGLE_SAFE_BROWSING_API_KEY` | Optional Google Safe Browsing API key. Missing configuration returns `unavailable`. |
| `OPENPHISH_FEED_URL` | OpenPhish feed URL. It has a default and can be overridden. |
| `URLHAUS_AUTH_KEY` | Optional abuse.ch URLhaus Auth-Key. |
| `CORS_ORIGINS` | Comma-separated browser origins allowed by the backend. |
| `REQUEST_TIMEOUT_SECONDS` | Timeout used for redirects and provider HTTP requests. |
| `MAX_REDIRECTS` | Maximum number of redirect hops followed by the resolver. |
| `MAX_RESPONSE_BYTES` | Maximum bounded body size consumed during fallback GET responses. |

Keep real credentials in `backend/.env`, which is ignored by Git. Never commit API keys.

### 10.6 Frontend environment

For the normal Vite setup, the existing `/api` proxy can be used without a separate value:

```powershell
Copy-Item frontend\.env.example frontend\.env
```

The example is:

```dotenv
# Leave blank to use the Vite /api proxy.
VITE_API_BASE_URL=
```

Set `VITE_API_BASE_URL=http://127.0.0.1:8000` only if the frontend should call the FastAPI server directly in another deployment setup.

### 10.7 Install and run the frontend

```powershell
cd frontend
npm install
npm run dev
```

Vite normally serves the app at `http://localhost:5173`. If that port is occupied, Vite reports the next available port.

### 10.8 Run the backend

From the repository root in a separate terminal with the virtual environment active:

```powershell
uvicorn app.main:app --app-dir backend --reload
```

- API: `http://127.0.0.1:8000`
- Swagger: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`
- Health: `http://127.0.0.1:8000/api/health`

Linux/macOS:

```bash
uvicorn app.main:app --app-dir backend --reload
cd frontend
npm run dev
```

Camera access generally requires `localhost` or HTTPS. If testing from a phone, use a network deployment or the upload-image option.

## 11. API Documentation

### `GET /api/health`

Reports service availability and local ML artifact status.

Example:

```json
{
  "status": "ok",
  "service": "qrguard-api",
  "ml": "available",
  "models": {
    "random_forest": {"available": true, "model": "Random Forest", "detail": "Artifact installed."},
    "xgboost": {"available": true, "model": "XGBoost", "detail": "Artifact installed."},
    "distilbert": {"available": false, "model": "DistilBERT", "detail": "No DistilBERT artifact."}
  }
}
```

### `GET /api/providers`

Reports whether provider credentials and local model artifacts are configured. It does not verify live provider health.

```json
{
  "openphish": {"configured": true},
  "urlhaus": {"configured": false},
  "google_safe_browsing": {"configured": false},
  "ml": {"configured": true, "models": {}}
}
```

### `POST /api/scan`

Analyzes one QR payload.

Request:

```json
{
  "payload": "https://example.com",
  "models": {
    "random_forest": true,
    "xgboost": true,
    "distilbert": true
  }
}
```

`payload` is required, 1–8192 characters. `models` is optional and defaults to all three model slots enabled.

Example URL response:

```json
{
  "ok": true,
  "scan_id": "uuid",
  "payload_type": "url",
  "display_value": "https://example.com",
  "original_url": "https://example.com",
  "resolved_url": "https://example.com",
  "redirect_chain": ["https://example.com"],
  "verdict": "safe",
  "risk_score": 5,
  "reasons": [],
  "threat_intelligence": {
    "openphish": {"status": "clean", "match": false, "detail": "No exact URL match in the latest cached feed."},
    "urlhaus": {"status": "unavailable", "match": null, "detail": "URLhaus Auth-Key is not configured."},
    "google_safe_browsing": {"status": "unavailable", "match": null, "detail": "Google Safe Browsing API key is not configured."}
  },
  "ml": {},
  "analysis": {
    "url_valid": true,
    "redirect_status": "resolved",
    "resolved": true,
    "resolution_detail": "Redirect resolution completed.",
    "selected_models": {}
  }
}
```

For Wi-Fi, contact and unsupported payloads, the backend returns appropriate `payload_type`, `details` and `not_applicable` or `unsupported` information. Wi-Fi and contact payloads set `ml` and `threat_intelligence` to `null`.

## 12. Security Considerations

- Absolute HTTP(S) URLs are the only payloads sent to URL analysis.
- Embedded usernames and passwords are rejected.
- Every resolver hop uses HTTP(S)-only validation.
- Private, loopback, link-local, multicast, reserved and unspecified destinations are blocked.
- DNS is resolved before connection, and resolved addresses are checked.
- Redirect counts and request timeouts are configurable and bounded.
- Fallback GET uses a range request and response consumption limit.
- External providers are never called for an SSRF-blocked destination.
- Provider failures remain `unavailable`; they are not interpreted as clean.
- ML predictions are not treated as proof of safety.
- DNS rebinding and infrastructure-level egress risks cannot be eliminated by application checks alone.
- Do not expose the development server directly to the public internet; add production authentication, rate limiting and centralized secrets where appropriate.

## 13. Screenshots

Existing screenshots are not committed. See [docs/screenshots/README.md](docs/screenshots/README.md) for capture instructions and placeholders. Suggested captures:

1. Main Scan interface
2. Camera or image scanning interface
3. Safe destination report
4. Dangerous destination report
5. Redirect chain, threat-intelligence and per-model details

## 14. Security Analysis and Evaluation

### A. Security Findings

Malicious QR codes expose users to redirect-based phishing, malware, fraudulent payment prompts and credential theft. The original QR URL is not enough: a URL shortener or QR redirect service can lead to a different destination at the time of resolution.

Threat intelligence is useful for confirming active known threats, but feeds may be stale or incomplete. Historical URLhaus records are not the same as an active match. Similarly, an ML legitimate prediction means that a model's text-based estimate was below its threshold; it is not a reputation result or a safety guarantee.

Server-side URL resolution creates SSRF risk because a user controls the initial URL and every redirect destination. QRGuard checks destination hosts and IP addresses before requests, limits redirects and network operations, and skips external and ML analysis for blocked destinations.

### B. Experimental Results

The following observations are demonstrated integration results supplied for the project, rather than a formal benchmark.

#### Experiment 1 - legitimate destination behind a QR redirect

- Original QR URL: `https://q.me-qr.com/av9ev2fm`
- Resolved destination: `https://example.com`
- Redirects: 1 hop
- All three selected ML models: legitimate
- Threat-intelligence checks: completed with no active match
- Final verdict: `safe`

This case shows a legitimate final destination reached through a QR redirect service. It demonstrates that redirect resolution can expose the destination for analysis. It does not prove every redirected QR link is safe.

#### Experiment 2 - confirmed malicious QR destination

- Original QR URL: `https://q.me-qr.com/6256cr7d`
- Resolved destination: `https://mongi.com.tw/`
- OpenPhish: confirmed active threat match
- All three ML models: legitimate
- Final verdict: `dangerous`
- Risk score: `100`

This case demonstrates why confirmed threat intelligence must outrank ML disagreement. The combined risk logic prioritises the active OpenPhish match even though every selected ML model classified the URL as legitimate.

### C. Performance Considerations

Scan latency depends on redirect resolution, external HTTP provider response times and local model loading/inference. Redirect and provider calls share bounded timeouts; scans can take longer or remain incomplete when external services are unavailable. DistilBERT has substantially greater memory and startup/inference cost than the traditional URL models. Random Forest and XGBoost load and cache their artifacts after first use.

Response body and redirect limits prevent unbounded processing, but they also mean that a destination may remain unresolved. No formal benchmark suite or quantitative throughput report is currently part of this README. There is no claimed scan-time measurement.

### D. Limitations and Potential Improvements

Existing limitations include dependency on external threat feeds, stale or missing provider data, ML false positives/false negatives, unknown emerging malicious domains and network/model availability.

Resolver security also has infrastructure boundaries. Application DNS and IP checks cannot eliminate every rebinding or egress risk; production deployment should add network-level controls and revalidation at connection time.

Potential improvements include formal benchmark automation, production caching, per-provider status monitoring, rate limiting, authenticated deployment, stronger DNS rebinding protections, model recalibration and periodic retraining.

### E. Lessons Learned

- QR code security requires resolving and analysing the destination, not merely displaying the QR payload.
- Redirect chains and shorteners hide destinations and should be visible in the report.
- Threat intelligence and ML provide complementary signals: intelligence can confirm known active threats, while ML can flag previously unseen URLs.
- Confirmed active matches should override a legitimate ML result.
- Historical or uncertain records must be distinguished from active matches.
- An unresolved URL must not be treated as safe.
- SSRF protections are mandatory for a server that follows user-supplied URLs.
- A safe verdict is an assessment of completed checks, not a guarantee of safety.

### F. Overall Evaluation

QRGuard currently provides end-to-end payload decoding, URL resolution, SSRF filtering, threat-provider integration, selectable local ML and a combined report. The demonstrated redirect and malicious-destination cases show how resolved destinations and threat precedence affect final verdicts.

Its combined approach is stronger than either threat feeds or URL models alone, but the project is not production-grade security software. External availability, stale feeds, model limitations, DNS infrastructure risks and the lack of formal performance benchmarking remain important caveats.

## 15. Limitations and Future Improvements

**Current limitations**

- Provider coverage depends on configured API keys and network availability.
- Threat feeds can be outdated or incomplete.
- URL-based ML can misclassify legitimate and malicious URLs.
- DVC model/data artifacts are not part of ordinary Git content.
- Camera support can vary by browser and secure-context requirements.
- No formal large-scale performance benchmark or production deployment is included.

**Potential improvements**

- Add independent provider retries and caching observability.
- Add formal benchmark and regression CI.
- Strengthen DNS rebinding and production egress controls.
- Add authentication and rate limiting for public deployment.
- Capture real screenshot evidence for the UI and reports.
- Establish a repeatable model retraining and validation schedule.

## 16. License

No license file is currently present in this repository. As a result, no license grant is explicitly provided. Consult the project owner before copying, redistributing or reusing it outside the repository context.
