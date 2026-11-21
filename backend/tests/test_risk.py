from app.risk import assess_risk


def test_confirmed_threat_overrides_benign_ml():
    intel = {"openphish": {"status": "match"}, "urlhaus": {"status": "clean"}, "google_safe_browsing": {"status": "clean"}}
    ml = {"status": "available", "prediction": "legitimate", "score": 0.01}
    verdict, score, reasons = assess_risk(intel, ml, {"status": "resolved", "redirect_chain": ["https://bad.test"]})
    assert verdict == "dangerous" and score == 100
    assert reasons


def test_missing_checks_never_become_safe():
    intel = {"openphish": {"status": "unavailable"}, "urlhaus": {"status": "clean"}, "google_safe_browsing": {"status": "clean"}}
    ml = {"status": "unavailable", "prediction": None}
    verdict, _, _ = assess_risk(intel, ml, {"status": "resolved", "redirect_chain": ["https://example.com"]})
    assert verdict == "unknown"


def test_suspicious_ml_is_suspicious():
    intel = {"openphish": {"status": "clean"}, "urlhaus": {"status": "clean"}, "google_safe_browsing": {"status": "clean"}}
    ml = {"status": "available", "prediction": "malicious", "score": 0.88}
    verdict, _, _ = assess_risk(intel, ml, {"status": "resolved", "redirect_chain": ["https://example.com"]})
    assert verdict == "suspicious"


def test_malicious_prediction_from_any_selected_model_is_suspicious():
    intel = {"openphish": {"status": "clean"}, "urlhaus": {"status": "clean"}, "google_safe_browsing": {"status": "clean"}}
    ml = {
        "status": "available",
        "requested_models": {"random_forest": True, "xgboost": True, "distilbert": False},
        "models": {
            "random_forest": {"status": "available", "prediction": "legitimate", "model": "RandomForest"},
            "xgboost": {"status": "available", "prediction": "malicious", "model": "XGBoost"},
            "distilbert": {"status": "disabled", "prediction": None, "model": "DistilBERT"},
        },
    }
    verdict, _, reasons = assess_risk(intel, ml, {"status": "resolved", "redirect_chain": ["https://example.com"]})
    assert verdict == "suspicious"
    assert any("XGBoost" in reason for reason in reasons)


def test_all_models_disabled_can_still_be_safe_when_all_intelligence_checks_are_clean():
    intel = {"openphish": {"status": "clean"}, "urlhaus": {"status": "clean"}, "google_safe_browsing": {"status": "clean"}}
    ml = {
        "status": "disabled", "requested_models": {"random_forest": False, "xgboost": False, "distilbert": False},
        "models": {},
    }
    verdict, _, reasons = assess_risk(intel, ml, {"status": "resolved", "redirect_chain": ["https://example.com"]})
    assert verdict == "safe"
    assert any("disabled" in reason.lower() for reason in reasons)
