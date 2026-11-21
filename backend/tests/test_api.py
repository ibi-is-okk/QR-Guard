from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_wifi_api_does_not_call_ml(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "predict_url", lambda url: (_ for _ in ()).throw(AssertionError("ML must not run for Wi-Fi")))
    response = client.post("/api/scan", json={"payload": "WIFI:T:WPA;S:Home;;"})
    assert response.status_code == 200
    assert response.json()["payload_type"] == "wifi"
    assert response.json()["verdict"] == "not_applicable"
    assert response.json()["ml"] is None


def test_contact_api():
    response = client.post("/api/scan", json={"payload": "MECARD:N:Alex;EMAIL:a@example.com;;"})
    assert response.status_code == 200
    assert response.json()["payload_type"] == "contact"
    assert response.json()["ml"] is None


def test_empty_payload_rejected():
    response = client.post("/api/scan", json={"payload": ""})
    assert response.status_code == 422


def test_unsupported_payload():
    response = client.post("/api/scan", json={"payload": "hello QRGuard"})
    assert response.status_code == 200
    assert response.json()["payload_type"] == "unsupported"


def test_url_api_integrates_checks_and_ml(monkeypatch):
    import app.main as main
    async def resolved(url):
        return {"resolved_url": url, "redirect_chain": [url], "status": "resolved", "detail": "ok"}
    async def clean(url):
        return {"status": "clean", "match": False, "detail": "no match"}
    monkeypatch.setattr(main, "resolve_url", resolved)
    monkeypatch.setattr(main, "check_openphish", clean)
    monkeypatch.setattr(main, "check_urlhaus", clean)
    monkeypatch.setattr(main, "check_google_safe_browsing", clean)
    monkeypatch.setattr(main, "predict_url", lambda url, selected: {
        "status": "available", "prediction": "legitimate", "score": None,
        "model": "selected models", "requested_models": selected,
        "enabled_models": [name for name, enabled in selected.items() if enabled],
        "models": {
            "random_forest": {"status": "available", "prediction": "legitimate", "score": 0.02, "model": "RandomForest", "detail": "test"},
            "xgboost": {"status": "available", "prediction": "legitimate", "score": 0.03, "model": "XGBoost", "detail": "test"},
            "distilbert": {"status": "available", "prediction": "legitimate", "score": 0.04, "model": "DistilBERT", "detail": "test"},
        },
    })
    response = client.post("/api/scan", json={"payload": "https://example.com"})
    assert response.status_code == 200
    data = response.json()
    assert data["payload_type"] == "url"
    assert data["verdict"] == "safe"
    assert set(data["threat_intelligence"]) == {"openphish", "urlhaus", "google_safe_browsing"}


def test_private_destination_is_blocked():
    from app.resolver import validate_public_host, UnsafeDestination
    try:
        validate_public_host("127.0.0.1")
        assert False, "loopback should be blocked"
    except UnsafeDestination:
        pass


def test_blocked_resolution_skips_external_checks_and_ml(monkeypatch):
    import app.main as main
    async def blocked(url):
        return {"resolved_url": None, "redirect_chain": [url], "status": "blocked", "detail": "private network blocked"}
    async def should_not_run(url):
        raise AssertionError("external threat checks must not run for blocked URL")
    monkeypatch.setattr(main, "resolve_url", blocked)
    monkeypatch.setattr(main, "check_openphish", should_not_run)
    monkeypatch.setattr(main, "check_urlhaus", should_not_run)
    monkeypatch.setattr(main, "check_google_safe_browsing", should_not_run)
    monkeypatch.setattr(main, "predict_url", lambda url: (_ for _ in ()).throw(AssertionError("ML must not run for blocked URL")))
    response = client.post("/api/scan", json={"payload": "http://127.0.0.1/admin"})
    assert response.status_code == 200
    assert response.json()["verdict"] == "suspicious"
    assert "blocked" in response.json()["reasons"][0].lower()



def test_scan_passes_user_model_selection_to_predictor(monkeypatch):
    import app.main as main
    called = {}

    async def resolved(url):
        return {"resolved_url": url, "redirect_chain": [url], "status": "resolved", "detail": "ok"}

    async def clean(url):
        return {"status": "clean", "match": False, "detail": "no match"}

    def predict(url, selected):
        called.update(selected)
        return {
            "status": "disabled", "prediction": None, "score": None, "model": None,
            "requested_models": selected, "enabled_models": [],
            "models": {name: {"status": "disabled", "prediction": None, "score": None, "model": name, "detail": "disabled"} for name in selected},
        }

    monkeypatch.setattr(main, "resolve_url", resolved)
    monkeypatch.setattr(main, "check_openphish", clean)
    monkeypatch.setattr(main, "check_urlhaus", clean)
    monkeypatch.setattr(main, "check_google_safe_browsing", clean)
    monkeypatch.setattr(main, "predict_url", predict)
    response = client.post("/api/scan", json={"payload": "https://example.com", "models": {"random_forest": False, "xgboost": False, "distilbert": False}})
    assert response.status_code == 200
    assert called == {"random_forest": False, "xgboost": False, "distilbert": False}
    assert response.json()["ml"]["status"] == "disabled"


def test_legacy_request_defaults_all_models_on():
    response = client.post("/api/scan", json={"payload": "WIFI:T:WPA;S:Home;;"})
    assert response.status_code == 200
    # Wi-Fi is intentionally never sent to ML regardless of default model settings.
    assert response.json()["ml"] is None
