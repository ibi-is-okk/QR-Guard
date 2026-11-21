"""QR payload identification. Wi-Fi and contact data never enter URL analysis."""
import re
import ipaddress
from urllib.parse import urlsplit, urlunsplit

WIFI_RE = re.compile(r"^WIFI:", re.I)
VCARD_RE = re.compile(r"^(BEGIN:VCARD|MECARD:)", re.I)


def _unescape(value: str) -> str:
    return value.replace(r"\;", ";").replace(r"\,", ",").replace(r"\:", ":").replace(r"\\", "\\")


def identify_payload(payload: str) -> dict:
    raw = payload.strip()
    if WIFI_RE.match(raw):
        fields = {}
        for part in re.split(r"(?<!\\);", raw[5:]):
            if ":" in part:
                key, value = part.split(":", 1)
                fields[key.upper()] = _unescape(value)
        ssid = fields.get("S", "(hidden or unspecified)")
        security = fields.get("T", "unknown")
        return {"payload_type": "wifi", "display_value": f"SSID: {ssid}; security: {security}", "details": {"ssid": ssid, "security": security, "hidden": fields.get("H", "false").lower() == "true"}}
    if VCARD_RE.match(raw):
        details = {}
        if raw.upper().startswith("MECARD:"):
            for part in re.split(r"(?<!\\);", raw[7:]):
                if ":" in part:
                    key, value = part.split(":", 1)
                    details[key.upper()] = _unescape(value)
        else:
            for line in raw.replace("\r", "").split("\n"):
                if ":" in line and not line.upper().startswith(("BEGIN:", "END:")):
                    key, value = line.split(":", 1)
                    details[key.split(";", 1)[0].upper()] = _unescape(value)
        name = details.get("FN") or details.get("N") or details.get("NAME") or "Contact"
        return {"payload_type": "contact", "display_value": name, "details": {k.lower(): v for k, v in details.items()}}
    # Only accept explicit HTTP(S) URLs. Do not guess that arbitrary text is a URL.
    try:
        parsed = urlsplit(raw)
        if parsed.scheme.lower() in {"http", "https"} and parsed.hostname:
            return {"payload_type": "url", "display_value": raw}
    except ValueError:
        pass
    return {"payload_type": "unsupported", "display_value": raw[:300], "details": {}}


def normalize_url(value: str) -> str:
    parsed = urlsplit(value.strip())
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError("Only absolute HTTP and HTTPS URLs are supported.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing embedded credentials are not supported.")
    raw_host = parsed.hostname
    try:
        address = ipaddress.ip_address(raw_host)
        host = f"[{address.compressed}]" if address.version == 6 else address.compressed
    except ValueError:
        host = raw_host.encode("idna").decode("ascii").lower().rstrip(".")
    port = parsed.port
    if port and not ((parsed.scheme.lower() == "http" and port == 80) or (parsed.scheme.lower() == "https" and port == 443)):
        netloc = f"{host}:{port}"
    else:
        netloc = host
    path = parsed.path or "/"
    return urlunsplit((parsed.scheme.lower(), netloc, path, parsed.query, ""))
