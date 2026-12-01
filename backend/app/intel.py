"""Threat-intelligence lookups. Provider failures are never interpreted as clean."""
import time
import httpx
from .config import get_settings

_openphish_cache = {"at": 0.0, "urls": set()}

async def check_openphish(url: str) -> dict:
    settings = get_settings()
    now = time.time()
    if now - _openphish_cache["at"] > 900:
        try:
            async with httpx.AsyncClient(timeout=settings.request_timeout_seconds, follow_redirects=True) as client:
                response = await client.get(settings.openphish_feed_url)
                response.raise_for_status()
                if len(response.content) > 10_000_000:
                    raise ValueError("OpenPhish feed exceeded size limit")
                if not response.text.strip():
                    raise ValueError("OpenPhish feed was empty")
                _openphish_cache["urls"] = set(line.strip() for line in response.text.splitlines() if line.strip())
                _openphish_cache["at"] = now
        except Exception as exc:
            return {"status": "unavailable", "match": None, "detail": f"OpenPhish unavailable ({type(exc).__name__})."}
    match = url in _openphish_cache["urls"]
    return {"status": "match" if match else "clean", "match": match, "detail": "Exact URL found in OpenPhish feed." if match else "No exact URL match in the latest cached feed."}


async def check_urlhaus(url: str) -> dict:
    settings = get_settings()
    if not settings.urlhaus_auth_key:
        return {
            "status": "unavailable",
            "match": None,
            "detail": "URLhaus Auth-Key is not configured."
        }

    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            response = await client.post(
                "https://urlhaus-api.abuse.ch/v1/url/",
                data={"url": url},
                headers={"Auth-Key": settings.urlhaus_auth_key}
            )
            response.raise_for_status()
            data = response.json()

        query_status = data.get("query_status")

        if query_status == "no_results":
            return {
                "status": "clean",
                "match": False,
                "url_status": None,
                "detail": "No URLhaus match."
            }

        if query_status != "ok":
            return {
                "status": "unavailable",
                "match": None,
                "detail": "URLhaus returned an unrecognized response."
            }

        url_status = data.get("url_status", "unknown")

        if url_status == "online":
            status = "match"
            detail = "URLhaus reports an active malicious URL."

        elif url_status == "offline":
            status = "historical"
            detail = "URLhaus has a historical record for this URL, but it is reported offline."

        else:
            status = "uncertain"
            detail = "URLhaus found a record, but its current URL status is unknown."

        return {
            "status": status,
            "match": True,
            "url_status": url_status,
            "detail": detail
        }

    except Exception as exc:
        return {
            "status": "unavailable",
            "match": None,
            "detail": f"URLhaus unavailable ({type(exc).__name__})."
        }

async def check_google_safe_browsing(url: str) -> dict:
    settings = get_settings()
    if not settings.google_safe_browsing_api_key:
        return {"status": "unavailable", "match": None, "detail": "Google Safe Browsing API key is not configured."}
    endpoint = f"https://safebrowsing.googleapis.com/v4/threatMatches:find?key={settings.google_safe_browsing_api_key}"
    body = {"client": {"clientId": "qrguard", "clientVersion": "1.0"}, "threatInfo": {"threatTypes": ["MALWARE", "SOCIAL_ENGINEERING", "UNWANTED_SOFTWARE", "POTENTIALLY_HARMFUL_APPLICATION"], "platformTypes": ["ANY_PLATFORM"], "threatEntryTypes": ["URL"], "threatEntries": [{"url": url}]}}
    try:
        async with httpx.AsyncClient(timeout=settings.request_timeout_seconds) as client:
            response = await client.post(endpoint, json=body)
            response.raise_for_status()
            data = response.json()
        matches = data.get("matches", [])
        matched = bool(matches)
        return {"status": "match" if matched else "clean", "match": matched, "detail": "Google Safe Browsing reports a threat match." if matched else "No Google Safe Browsing match."}
    except Exception as exc:
        return {"status": "unavailable", "match": None, "detail": f"Google Safe Browsing unavailable ({type(exc).__name__})."}
