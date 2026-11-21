# Per-scan ML model selection

The Settings tab has independent switches for Random Forest, XGBoost and DistilBERT. The default is all enabled. The browser stores the user's choice locally and sends the switches in the `models` object on `POST /api/scan`.

- Switch off a classifier to skip its artifact loading and inference for the scan.
- DistilBERT usually has the largest local compute cost; disable it to reduce CPU/GPU model work when fast responses matter more than running every classifier.
- If a selected model is not trained or its optional runtime dependencies are missing, its result is `unavailable`.
- If a model was deliberately switched off, its result is `disabled` and must not be interpreted as a clean prediction.
- Threat-intelligence and redirect-resolution checks continue even when all ML models are off.
- A malicious result from any selected, successfully executed model contributes to a Suspicious verdict. Confirmed threat-intelligence matches always override model output and produce Dangerous.
- No model probabilities are averaged. Each model's malicious-class score is shown separately.

Turning off a model reduces only local ML inference work. It does not guarantee a proportional reduction in total scan time because URL resolution and remote threat-intelligence providers may dominate the response time.
