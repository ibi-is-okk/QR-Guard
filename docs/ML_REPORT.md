# QRGuard: Machine-Learning URL Analysis (Security Analysis)

This section explains how QRGuard decides whether a URL inside a QR code looks like
phishing. It covers the data, the problems we found in the data and how we fixed them, the
eight models we compared, how we evaluated them, and what the results mean. All numbers come
from the files in `ml/reports/`: `comparison.csv`, `metrics/*.json`, `colab/metrics/*.json`,
`prepare_stats.json` and `metrics/allowlist_effect.json`. They can be reproduced with
`dvc repro` (see [`ml/README.md`](../ml/README.md)).

---

## 1. Problem and threat model

**Quishing** (QR-code phishing) hides a malicious link inside a QR code. It works well for attackers because:

- **The victim cannot see the link before scanning.** A QR code is opaque; on a phone the URL
  is shown briefly, if at all, and people rarely read it.
- **It bypasses email and web filters.** A QR code in an email is an image, so link scanners
  that rewrite or check URLs never see it. QR codes on posters, parking meters, restaurant
  tables, parcels or fake invoices never pass through a filter at all.
- **It moves the victim to a less protected device.** The scan happens on a personal phone, often
  outside corporate security tools.

**Attacker capabilities we assume:**

- registers new or look-alike domains (`meezan-bank-kyc.online`);
- hosts pages on free or user-content platforms (Cloudflare Pages/Workers, Firebase, Google
  Forms, Vercel, Netlify, …);
- hides the destination behind URL shorteners and QR redirect services;
- imitates well-known brands, including local ones (banks, wallets and government services
  in Pakistan such as Meezan, HBL, JazzCash, Easypaisa and NADRA).

**Why ML is needed beyond blocklists.** QRGuard also checks threat-intelligence feeds
(OpenPhish, and URLhaus and Google Safe Browsing when configured). Blocklists are
precise but slow: a phishing URL is only listed after someone has reported and confirmed it,
while most phishing pages live for hours or days. A model that judges the *URL string itself*
gives a signal for a URL that no list has seen yet. That is exactly the case our held-out
"fresh OpenPhish" test measures (section 3.3).

**Scope.** The models look only at the URL text. They do not download or render the page.
They are one input to QRGuard's verdict, together with threat intelligence and the backend's
redirect resolution and SSRF protection, and they are never treated as proof that a URL is safe.

---

## 2. Data

### 2.1 Sources

| Source | What we used | Raw rows used | Link | Licence / terms |
|---|---|---|---|---|
| **Kaggle "Malicious URLs dataset"** (sid321axn) | `benign` → legitimate; `phishing` and `malware` → malicious; `defacement` dropped | 428,103 benign, 126,631 malicious | [kaggle.com/datasets/sid321axn/malicious-urls-dataset](https://www.kaggle.com/datasets/sid321axn/malicious-urls-dataset) | Listed as CC0 (public domain) on dataset indexes; confirm on the Kaggle page before redistributing |
| **PhiUSIIL Phishing URL Dataset** (Prasad & Chandra, 2024) | URL column; label 1 = legitimate, 0 = phishing (we verified this against well-known sites) | 134,850 legitimate, 100,945 phishing | [UCI #967](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset), mirror on [Mendeley Data](https://data.mendeley.com/datasets/shwpxscxy2) (SHA-256 checked) | CC BY 4.0. Cite: A. Prasad, S. Chandra, *Computers & Security* 136 (2024), doi:10.1016/j.cose.2023.103545 |
| **PhishTank** "online-valid" feed | all rows are community-verified phishing | 41,135 | [phishtank.org](https://phishtank.org), `data.phishtank.com/data/online-valid.csv` | Free to use; see PhishTank's developer terms (attribution, app key recommended) |
| **OpenPhish** community feed (held-out test only) | snapshot taken on 2026-11-30 | 300 URLs on 226 hosts | [openphish.com](https://openphish.com), [github.com/openphish/public_feed](https://github.com/openphish/public_feed) | Free community feed; see OpenPhish's terms of use |
| **Tranco** top-sites list (allowlist only) | list `648JX` (created 2026-11-29), top 10,000 registered domains | 10,000 | [tranco-list.eu](https://tranco-list.eu) | Research list; cite: V. Le Pochat et al., "Tranco: A Research-Oriented Top Sites Ranking Hardened Against Manipulation", NDSS 2019 |
| URLhaus (abuse.ch) | **not used** | – | [urlhaus.abuse.ch](https://urlhaus.abuse.ch) | Bulk download now requires an Auth-Key; the unauthenticated endpoint returns HTTP 410 |

### 2.2 Final dataset

After cleaning and balancing (section 2.3), the dataset has **299,996 URLs, half legitimate and
half malicious**:

| Class / source | URLs |
|---|---|
| Legitimate, Kaggle | 94,859 |
| Legitimate, PhiUSIIL | 55,139 |
| Malicious, Kaggle | 66,816 |
| Malicious, PhiUSIIL | 66,816 |
| Malicious, PhishTank | 16,366 |

No single source dominates the malicious class. Per-source caps are set in `params.yaml`:
Kaggle 45%, PhiUSIIL 45%, PhishTank 25%.

### 2.3 Preprocessing and the shortcut-learning problems we fixed

A model can score well by learning *where a URL came from* instead of *whether it is
phishing*. When we combined the datasets we found several of these shortcuts. Each one would
have inflated our test scores and then failed on real QR codes:

1. **Scheme and `www.`.** One source writes URLs with `http(s)://` and `www.`, the other
   mostly without, and the presence of the scheme differs between the classes. A model would
   learn "starts with https → this dataset → this label". **Fix:** `normalize_for_model`
   removes the scheme and a leading `www.` before any model sees the URL. The `has_https`
   feature is still computed but is excluded from the model input (`params.yaml`).
2. **Letter case.** PhiUSIIL is entirely lower-case while Kaggle is mixed case, so case alone
   leaks the source. **Fix:** the whole URL is lower-cased.
3. **Bare homepages.** 100% of PhiUSIIL's legitimate URLs are bare host names (`example.com`),
   but only 20.5% of Kaggle's legitimate URLs are. "Has a path" would then mean "malicious".
   **Fix:** we matched the share of bare host-only URLs in both classes. After the fix it is
   49.71% for each class.
4. **QR redirectors and URL shorteners.** Links such as `bit.ly/…` or `qrco.de/…` say nothing
   about their destination, and they appear mostly in one class. **Fix:** we dropped 16,458 of them.
   The backend resolves redirects before ML runs, so the model sees the final URL instead.
5. **Platform hosts.** Some hosts appear thousands of times (e.g. `docs.google.com` in
   phishing, big news sites in benign), so "this host = this label" would be memorised.
   **Fix:** we kept at most 50 URLs per host and class, which dropped 179,307 rows.
6. **TLD skew.** Recent phishing over-uses some TLDs: in our malicious PhishTank data, 12.6% of
   URLs are `.app` and 9.7% are `.dev`. These are rare in the legitimate data. This is partly a
   real signal, but it is also a dataset artefact, and we could **not** fully remove it
   (section 8).

Other cleaning:

- We dropped 4,104 URLs that appeared with both labels.
- We dropped 9 URLs that also appeared in the fresh OpenPhish snapshot.
- We dropped 1,076 PhishTank reports from the 7 days before the snapshot, so the fresh test
  stays genuinely unseen.

### 2.4 Splits: hostname-disjoint, plus a temporal hold-out

- **Hostname-disjoint 70 / 15 / 15 split.** All URLs of one host go to exactly one of
  train, validation or test (`GroupShuffleSplit` grouped by host, with asserts).
  The model is therefore always tested on websites it has never seen, which is the realistic
  case for new phishing domains.

  | Split | Legitimate | Malicious | Hosts |
  |---|---|---|---|
  | Train | 105,051 | 104,998 | 161,193 |
  | Validation | 22,391 | 22,863 | 34,541 |
  | Test | 22,556 | 22,137 | 34,542 |

- **Temporal hold-out ("fresh OpenPhish").** 300 phishing URLs from the OpenPhish feed on
  2026-11-30 are removed from all training data and never used to train or tune anything. They
  measure how well each model generalises to phishing that is newer than its training data.

---

## 3. Models and evaluation

### 3.1 The eight models

| Model | Family | Input | Why we included it |
|---|---|---|---|
| Logistic Regression | classical | 49 hand-crafted features | Simple linear baseline |
| Random Forest | classical | 49 features | Non-linear, robust to feature scale, easy to explain (**deployed**) |
| XGBoost | classical | 49 features | Gradient boosting, usually the strongest tabular model (**deployed**) |
| Char n-gram TF-IDF + LR | classical (text) | character 1–5-grams of the URL | Strong text baseline with no hand-made features |
| Char CNN | deep learning | URL characters (max 200) | Learns local character patterns; very small |
| Char BiLSTM | deep learning | URL characters (max 200) | Reads the URL as a sequence in both directions |
| DistilBERT | transformer | URL tokenised so its structure is kept (scheme / host / path / query), max 64 tokens | Pre-trained language model; about half the size and cost of BERT (**deployed**) |
| BERT (base) | transformer | same as DistilBERT | Upper reference for the transformer family |

The 49 features (`ml/src/qrguard_ml/features.py`) cover:

- length and character counts, digits and entropy;
- subdomain depth, IP hosts and port use;
- suspicious words, risky TLDs and shortener hosts;
- brand-name and look-alike indicators, including local brands.

How the models were trained:

- **Classical models:** tuned on a small grid by validation ROC-AUC. The chosen settings were:
  - RF: 200 trees, max depth 20;
  - XGBoost: depth 9, 268 boosting rounds with early stopping;
  - LR: C = 10;
  - char n-gram LR: C = 4.
- **Deep and transformer models:** trained on a Google Colab NVIDIA L4 GPU on exactly the
  same splits (3 epochs each with early stopping).
  - DistilBERT: lr 5e-5, batch 128.
  - BERT: lr 3e-5, batch 128.
  - CNN and BiLSTM: lr 2e-3, batch 512.
  - Training time: CNN 45 s, BiLSTM 109 s, DistilBERT 467 s, BERT 912 s.

### 3.2 Choosing decision thresholds

A scanner that warns on harmless QR codes is soon ignored, so we control the **false-positive
rate (FPR)** explicitly instead of using the default 0.5 cut-off:

- For each model we chose, **on the validation set**, the threshold with the highest recall
  whose FPR is at most 1%, 2% and 5%.
- The app uses the **2% FPR** threshold. The values are RF 0.787, XGBoost 0.834 and
  DistilBERT 0.931.
- All test numbers below use these validation-chosen thresholds. The test set is never used
  for any choice.

### 3.3 Metrics

- **Accuracy, precision, recall, F1, FPR**: on the test split at the deployed (2% FPR) threshold.
- **ROC-AUC**: ranking quality over all thresholds.
- **Recall at 1/2/5% FPR**: the share of malicious test URLs caught at each validation-chosen
  threshold.
- **Fresh OpenPhish detection**: the share of the 300 held-out fresh phishing URLs flagged at the 2%
  threshold.
- **CPU latency**: time to score one URL on a laptop CPU (1 thread, preprocessing included,
  mean over the same 1,000 test URLs for every model).
- **Size**: the model files on disk.

---

## 4. Results

### 4.1 Comparison of all eight models

Test split: 44,693 URLs. Fresh: 300 OpenPhish URLs. Sorted by ROC-AUC.

| Model | Family | Deployed | Accuracy | Precision | Recall | F1 | FPR | ROC-AUC | Recall @1% FPR | Recall @2% FPR | Recall @5% FPR | Fresh detection | CPU ms / URL | Size MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| BERT | transformer | no | 0.837 | 0.970 | 0.693 | 0.808 | 0.021 | **0.949** | 0.616 | **0.693** | **0.787** | **0.963** | 129.2 | 438.7 |
| DistilBERT | transformer | **yes** | 0.836 | 0.969 | 0.691 | 0.806 | 0.022 | 0.949 | **0.623** | 0.691 | 0.783 | 0.953 | 63.1 | 268.6 |
| Char n-gram LR | classical | no | 0.808 | 0.967 | 0.634 | 0.766 | 0.021 | 0.933 | 0.562 | 0.634 | 0.732 | 0.920 | 1.4 | 6.4 |
| Char CNN | deep learning | no | 0.787 | 0.966 | 0.590 | 0.732 | 0.020 | 0.920 | 0.508 | 0.590 | 0.697 | 0.820 | 2.9 | 1.0 |
| Char BiLSTM | deep learning | no | 0.779 | 0.965 | 0.574 | 0.720 | 0.021 | 0.915 | 0.506 | 0.574 | 0.682 | 0.937 | 2.5 | 0.9 |
| XGBoost | classical | **yes** | 0.731 | 0.962 | 0.475 | 0.636 | 0.019 | 0.869 | 0.406 | 0.475 | 0.587 | 0.580 | 1.6 | 6.6 |
| Random Forest | classical | **yes** | 0.722 | 0.957 | 0.460 | 0.622 | 0.020 | 0.866 | 0.386 | 0.460 | 0.580 | 0.510 | 28.1 | 53.9 |
| Logistic Regression | classical | no | 0.643 | 0.937 | 0.300 | 0.455 | 0.020 | 0.792 | 0.218 | 0.300 | 0.414 | 0.500 | 1.1 | 0.002 |

Latency was measured on an 8 GB laptop and varies by a few milliseconds between runs. The
ordering is stable.

### 4.2 Figures

**Recall at 2% FPR and fresh OpenPhish detection.** Solid bars show test recall at the deployed
threshold. Hatched bars show detection of the held-out fresh phishing URLs.

![Recall at 2% FPR and fresh detection](../ml/reports/figures/comparison_recall_fresh.png)

**ROC curves of all eight models.** The right panel zooms into the 0–10% FPR region that
matters for a scanner. The dotted line marks the deployed 2% FPR.

![ROC curves](../ml/reports/figures/comparison_roc.png)

**Speed vs ranking quality.** Single-URL CPU latency (log scale) against ROC-AUC. Circled points
are the models deployed in the app.

![Latency vs ROC-AUC](../ml/reports/figures/comparison_latency_auc.png)

### 4.3 Key findings

1. **DistilBERT matches BERT at about half the cost.**

   | | DistilBERT | BERT |
   |---|---|---|
   | ROC-AUC | 0.9490 | 0.9494 |
   | Recall at 2% FPR | 0.691 | 0.693 |
   | Fresh detection | 0.953 | 0.963 |
   | CPU latency (ms) | 63.1 | 129.2 |
   | Size (MB) | 269 | 439 |

   Running at 2.0× the speed and 61% of the size, DistilBERT is the transformer to serve.
2. **Transformers catch about 22 percentage points more phishing than the classical feature
   models at the same false-positive rate.**
   - Recall at 2% FPR: DistilBERT 0.691 vs XGBoost 0.475 (+21.6 points) and RF 0.460 (+23.1 points).
   - On fresh phishing the gap is wider: 0.953 vs 0.580 and 0.510.
   - Hand-crafted features describe *what a URL looks like in general*. Learned models pick up
     the actual character and token patterns of phishing URLs.
3. **Character-level models are very strong for their size.**
   - Char n-gram LR (6.4 MB, 1.4 ms) beats both deployed feature models on recall, F1,
     ROC-AUC and fresh detection (ROC-AUC 0.933, fresh 0.920), at a similar FPR (2.1% vs 1.9–2.0%).
   - The char CNN (1.0 MB) reaches ROC-AUC 0.920.
   - The BiLSTM (0.9 MB) detects 93.7% of fresh phishing, close to the transformers, at under
     1/300 of DistilBERT's size.
4. **Feature-based RF and XGBoost generalise worst to new phishing.** They catch 51% and 58% of the
   fresh URLs, compared with 82–96% for every learned text model.
5. **Precision is high everywhere.** It ranges from 0.937 to 0.970 at the deployed threshold,
   because the threshold was chosen for a low FPR. The trade-off is recall.

### 4.4 Why the app runs Random Forest + XGBoost + DistilBERT

The app has three user-switchable model slots, fixed by the project design (Settings tab).

- **DistilBERT** is the best accuracy-for-cost model (finding 1).
- **Random Forest and XGBoost** are fast on a CPU, need no deep-learning runtime, and work from
  features that can be explained to a user (e.g. "suspicious words", "look-alike brand").
  They keep the ML check working if PyTorch is not installed on the server.
- A scan is flagged as malicious if **any** enabled model flags it. On the test set this
  combination reaches 0.725 recall and 0.977 fresh detection, but its FPR is 4.32%, because each
  model's 2% of false alarms add up (`allowlist_effect.json`, without the allowlist).

Honest note: the comparison shows that the char n-gram LR would be a better lightweight
partner for DistilBERT than RF or XGBoost (section 9).

---

## 5. Known-good domain layer (allowlist)

### 5.1 Why

URL-only models cannot know that a URL belongs to a reputable site. `https://github.com/login`
looks exactly like a credential-phishing URL: RF scores it 0.81 and DistilBERT 0.98, both above
their thresholds, so QRGuard called GitHub's real sign-in page "suspicious".

### 5.2 How it works

The code is in `ml/src/qrguard_ml/allowlist.py`. The settings are in `params.yaml`
(`allowlist.enabled`, `top_n`, `tranco_list_id`).

- **Reputation source.** Tranco top 10,000 registered domains. Tranco combines five popularity
  providers over 30 days and was designed to resist manipulation. The list ID is pinned for
  reproducibility.
- **Never trusted, even if the domain is popular:**
  - User-content platforms (192 of the top 10,000 domains), checked by exact host or parent
    domain. Examples: Google Docs/Forms/Drive/Sites, SharePoint/OneDrive, Firebase,
    Pages/Workers, Vercel, Netlify, GitHub Pages, S3/CloudFront; website builders; file
    sharing; form builders; dynamic DNS (`duckdns.org`); managed-hosting customer subdomains
    (`pantheonsite.io`); cloud object storage (`aliyuncs.com`); email-marketing pages and click
    trackers (`campaign-archive.com`); paste sites; URL shorteners and QR redirectors.
  - URLs with an embedded URL or a redirect path (`google.com/url?q=…`, `google.com/amp/s/…`,
    `bing.com/ck/a…`).
  - `user@host` URLs and IP addresses.
- **Effect.** Every model still runs. Its raw score is kept, and the prediction becomes
  "legitimate" with an explanation, e.g. *"Trusted domain github.com (Tranco top 10,000, rank 34);
  raw DistilBERT score 0.98 (the model alone would have flagged it)."*
- **Offline.** Registered domains are parsed with the Public Suffix List snapshot bundled in
  `tldextract`, so no network calls happen during a scan.

**How the exclusion list was built.** The first version only excluded the platforms we listed
up front. Measuring it showed that 1,806 malicious test URLs sat on "trusted" domains, most of
them on hosting, dynamic-DNS and storage platforms. We then extended the list **by platform
category, using the validation split** (not the test split) to find the platforms still being
abused. On validation, this cut PhishTank and PhiUSIIL phishing on trusted domains from 851 to 25.
Because we had already looked at the test split once, the final test numbers below may be
slightly optimistic.

### 5.3 Measured effect

Deployed thresholds, test split (44,693 URLs), fresh = 300 OpenPhish URLs:

| Model | Test FPR without → with | FP removed | Test recall without → with | Recall on recent phishing (PhishTank + PhiUSIIL) | Recall on Kaggle malicious | Fresh detection without → with |
|---|---|---|---|---|---|---|
| Random Forest | 2.02% → 1.79% | 51 of 455 | 0.460 → 0.447 | 0.558 → 0.558 | 0.340 → 0.312 | 0.510 → 0.510 |
| XGBoost | 1.87% → 1.64% | 52 of 421 | 0.475 → 0.461 | 0.568 → 0.567 | 0.361 → 0.332 | 0.580 → 0.580 |
| DistilBERT | 2.19% → 1.94% | 57 of 494 | 0.691 → 0.659 | 0.742 → 0.740 | 0.627 → 0.560 | 0.953 → 0.953 |
| Any of the three (app rule) | 4.32% → 3.81% | 114 of 974 | 0.725 → 0.691 | 0.770 → 0.768 | 0.670 → 0.597 | 0.977 → 0.977 |

How to read this:

- **False positives drop by about 11–12%** for every model. Only 1,999 of 22,556 legitimate test
  URLs (8.9%) are on top-10k domains. Most false alarms are on smaller, less-known sites, which
  a popularity list cannot help with.
- **On recent phishing, recall loses at most 0.2 points.** On the fresh OpenPhish set it loses
  nothing: none of the 300 fresh URLs is on a trusted domain.
- **The visible recall drop comes almost entirely from old Kaggle labels.**
  - 989 malicious test URLs are on trusted domains: 950 from Kaggle, 24 from PhiUSIIL and 15
    from PhishTank.
  - The most common Kaggle ones are pages such as `tools.ietf.org/html/rfc2602`,
    `gnu.org/software/classpath/`, `support.microsoft.com/?kbid=…` and university homepages.
    These are most likely mislabelled or long-cleaned compromised pages, not phishing.
  - So part of this "lost recall" is the allowlist correcting label noise, not a real miss.
- **The trade-off is real.** Phishing hosted on a *compromised* popular site, or on a
  user-content platform we have not listed, will now be marked legitimate by the ML layer.
  Threat intelligence (OpenPhish, Safe Browsing) still checks every URL, and the backend's
  verdict still requires positive evidence before it says "Safe".

### 5.4 Effect on the six demonstration scans

Rescanned through the running backend after enabling the allowlist:

| URL | ML before | ML after | Verdict before → after |
|---|---|---|---|
| `https://www.google.com` | legitimate (max 0.31) | legitimate, trusted (rank 1) | unknown → unknown |
| `https://github.com/login` | **malicious** (RF 0.81, DistilBERT 0.98) | legitimate, trusted (rank 34), raw scores kept | **suspicious → unknown** |
| `https://docs.google.com/forms/d/e/abc/viewform` | legitimate (max 0.72) | unchanged: Google Forms is excluded | suspicious → suspicious (unresolvable destination) |
| `http://meezan-bank-kyc.online/verify` | not run (blocked by backend policy) | not run | suspicious → suspicious |
| fresh OpenPhish `…workers.dev` | malicious (all three ≥ 0.95) | unchanged: Workers is excluded | suspicious → suspicious |
| fresh OpenPhish `…pages.dev` | malicious (all three ≥ 0.99) | unchanged: Pages is excluded | dangerous → dangerous |

---

## 6. Deployment details

- **Inference runs in-process in the FastAPI backend** (`from qrguard_ml import predict_url`).
  The result format is documented in [`ml/README.md`](../ml/README.md).
- Per scan, single-threaded CPU latency is about 28 ms for RF, 1.6 ms for XGBoost and 63 ms for
  DistilBERT.
- Models, data and per-URL scores are versioned with **DVC**. Every evaluation is logged to
  **MLflow** (experiment `qrguard-url-classification`). This includes the separate
  `*_with_allowlist` runs.
- The Colab-trained models were re-scored locally on 500 test URLs each to check that local
  preprocessing matches Colab. The maximum absolute score difference was:

  | Model | Max abs diff |
  |---|---|
  | DistilBERT | 0.006 |
  | BERT | 0.014 |
  | CNN | 0.004 |
  | BiLSTM | 0.001 |

---

## 7. Security considerations

- **No network calls during ML inference.** The allowlist uses a bundled suffix list; models
  load from disk.
- **Resource limits.** One URL per call, single-threaded scoring and a 64-token cap for
  DistilBERT bound the work per request. 3.4% of URLs are longer than 64 tokens and are
  truncated, which keeps the start of the URL (scheme, host and the beginning of the path).
- **Fail-safe defaults.** If a model artifact is missing or fails, that slot reports
  `unavailable` and the others still run. If the allowlist file is missing, unreadable, or
  `tldextract` is not installed, nothing is trusted.
- **The ML layer never declares a URL safe.** It only adds evidence. The backend states that a
  "legitimate" ML result is "not proof of safety".

---

## 8. Limitations

- **Dataset age and label noise.** The Kaggle data is older and contains pages that are clearly
  not phishing (RFCs, university pages) labelled as malicious. It also limits how meaningful the
  test recall is for today's attacks.
- **Small fresh snapshot.** The temporal hold-out is 300 URLs from a single day, on 226 hosts.
  One URL is 0.33 percentage points of fresh detection, so small differences between models
  there are not significant.
- **URLhaus not available.** Its bulk feed now needs an API key, so malware-distribution URLs are
  under-represented.
- **TLD skew remains.** `.app` and `.dev` are much more common in our phishing data than in our
  legitimate data. Models may over-flag legitimate sites on those TLDs.
- **Login-page false positives.** Paths like `/login`, `/signin` and `/verify` push scores up.
  The allowlist fixes this only for top-10k domains; smaller legitimate sites with login pages
  can still be flagged.
- **App-level false-positive rate.** Each model is tuned to a 2% FPR, but flagging when *any* of
  three models fires gives 4.32% on the test set (3.81% with the allowlist).
- **DistilBERT latency.** 63 ms per URL on a laptop CPU is fine for one scan at a time, but it
  is 40× slower than XGBoost and needs PyTorch (~270 MB model).
- **Adversarial evasion.** Attackers can register domains that look benign, keep URLs short, or
  host on platforms that look like everyone else's traffic. A URL-only model cannot see page
  content, and character-level models can be probed and evaded.
- **Allowlist risks.**
  - A compromised top-10k site, or a user-content platform missing from our exclusion list, will
    be trusted.
  - The Tranco list must be refreshed (by changing the pinned ID) as popularity changes.
- **Our own test exposure.** We inspected the test split once while designing the allowlist
  exclusions (section 5.2), so the allowlist test numbers may be slightly optimistic.

---

## 9. Lessons learned

1. **Check for shortcuts before trusting a high score.** Merging datasets introduced six
   different source "fingerprints" (scheme, case, homepages, shorteners, hosts, TLDs). Removing
   them lowered our numbers but made them honest.
2. **Split by host, not by URL.** Random URL splits put the same phishing site in train and
   test, so the model only has to recognise the site again.
3. **Pick thresholds for the error you can afford.** Fixing the false-positive rate on
   validation (2%) and reporting recall at that point is more useful for a scanner than accuracy
   at 0.5.
4. **Test on newer data.** The fresh OpenPhish snapshot exposed what the main test split hid:
   feature-based models catch only 51–58% of new phishing, while text models catch 82–96%.
5. **Smaller can be enough.** DistilBERT equals BERT at half the cost. A 6 MB character n-gram
   model beats both deployed tree models.
6. **Domain reputation and URL models complement each other, and need guard rails.** A popularity
   allowlist fixes obvious false positives, but it is only safe with an explicit list of
   platforms where anyone can publish. That list is best built by measuring where phishing
   actually lives, on validation data.
7. **Reproducibility needs care.** Re-running training with multi-threaded XGBoost did not
   reproduce the same model bit for bit (268 vs 282 boosting rounds). Versioning the artifacts
   with DVC let us restore the exact evaluated models.
