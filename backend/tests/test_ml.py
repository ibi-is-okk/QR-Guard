from qrguard_ml.features import extract_features
from qrguard_ml.predict import predict_url
from qrguard_ml.transformer import url_to_transformer_text


def test_feature_extraction_is_numeric_and_deterministic():
    first = extract_features("https://example.com/login?id=123")
    second = extract_features("https://example.com/login?id=123")
    assert first == second
    assert all(isinstance(value, float) for value in first.values())
    assert first["has_https"] == 1.0
    assert first["suspicious_word_count"] >= 1.0


def test_predictor_reports_independent_model_states(monkeypatch):
    import qrguard_ml.predict as predictor
    monkeypatch.setattr(predictor, "_predict_classic", lambda *args: (_ for _ in ()).throw(AssertionError("disabled classifier must not run")))
    monkeypatch.setattr(predictor, "predict_distilbert", lambda *args: (_ for _ in ()).throw(AssertionError("disabled transformer must not run")))
    result = predict_url("https://example.com", {
        "random_forest": False,
        "xgboost": False,
        "distilbert": False,
    })
    assert result["status"] == "disabled"
    assert result["prediction"] is None
    assert result["enabled_models"] == []
    assert set(result["models"]) == {"random_forest", "xgboost", "distilbert"}
    assert all(item["status"] == "disabled" for item in result["models"].values())


def test_predictor_does_not_run_disabled_models():
    result = predict_url("https://example.com", {
        "random_forest": False,
        "xgboost": False,
        "distilbert": True,
    })
    assert result["requested_models"]["random_forest"] is False
    assert result["models"]["random_forest"]["status"] == "disabled"
    assert result["models"]["xgboost"]["status"] == "disabled"
    assert result["models"]["distilbert"]["status"] in {"available", "unavailable"}


def test_url_specific_tokenization_preserves_url_structure():
    text = url_to_transformer_text("https://login.example.com/account?id=42")
    assert "scheme" in text
    assert "host" in text
    assert "login" in text
    assert "path" in text
    assert "query" in text
    assert "=" in text
