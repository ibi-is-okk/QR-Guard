from app.payloads import identify_payload, normalize_url


def test_url_payload():
    result = identify_payload("https://example.com/path")
    assert result["payload_type"] == "url"
    assert normalize_url(result["display_value"]) == "https://example.com/path"


def test_wifi_is_not_url():
    result = identify_payload("WIFI:T:WPA;S:Campus WiFi;P:secret;;")
    assert result["payload_type"] == "wifi"
    assert result["details"]["ssid"] == "Campus WiFi"


def test_vcard_is_contact():
    result = identify_payload("BEGIN:VCARD\nVERSION:3.0\nFN:Alex Example\nEMAIL:alex@example.com\nEND:VCARD")
    assert result["payload_type"] == "contact"
    assert result["display_value"] == "Alex Example"


def test_unsupported_and_invalid_scheme():
    assert identify_payload("just some text")["payload_type"] == "unsupported"
    try:
        normalize_url("file:///etc/passwd")
        assert False, "file scheme should be rejected"
    except ValueError:
        pass


def test_ipv6_normalization_keeps_brackets():
    assert normalize_url("http://[::1]:8080/a") == "http://[::1]:8080/a"
