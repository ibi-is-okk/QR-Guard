"""Bounded URL resolver with SSRF checks on every redirect destination."""
import ipaddress
import socket
from urllib.parse import urljoin, urlsplit
import httpx
from .config import get_settings


class UnsafeDestination(ValueError):
    pass


def validate_public_host(host: str) -> None:
    try:
        ip = ipaddress.ip_address(host)
        addresses = [ip]
    except ValueError:
        try:
            infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
            addresses = list({ipaddress.ip_address(info[4][0]) for info in infos})
        except socket.gaierror as exc:
            raise UnsafeDestination("The destination hostname could not be resolved.") from exc
    if not addresses:
        raise UnsafeDestination("The destination hostname has no address records.")
    for ip in addresses:
        if not ip.is_global or ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            raise UnsafeDestination("Private, local, reserved or non-public network destinations are blocked.")


async def resolve_url(start_url: str) -> dict:
    settings = get_settings()
    current = start_url
    chain = []
    timeout = httpx.Timeout(settings.request_timeout_seconds)
    # Many sites (e.g. Wikipedia) answer HEAD from non-browser clients with 403, so look like a browser.
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, headers=headers) as client:
        for _ in range(settings.max_redirects + 1):
            parsed = urlsplit(current)
            if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                raise UnsafeDestination("Redirect target is not a valid HTTP(S) URL.")
            validate_public_host(parsed.hostname)
            chain.append(current)
            try:
                try:
                    response = await client.head(current)
                except httpx.HTTPError:
                    response = None
                if response is None or response.status_code in {403, 405, 429, 501}:
                    # Stream the fallback GET so a server ignoring Range cannot force
                    # the scanner to download an unbounded response body: stop reading
                    # at the size limit (the status line and headers are all we need).
                    async with client.stream("GET", current, headers={"Range": "bytes=0-0"}) as streamed:
                        response_status = streamed.status_code
                        response_headers = streamed.headers
                        if response_status not in {301, 302, 303, 307, 308}:
                            consumed = 0
                            async for chunk in streamed.aiter_bytes():
                                consumed += len(chunk)
                                if consumed > settings.max_response_bytes:
                                    break
                        response = type("BoundedResponse", (), {"status_code": response_status, "headers": response_headers})()
            except httpx.HTTPError as exc:
                return {"resolved_url": current, "redirect_chain": chain, "status": "unresolved", "detail": f"Could not resolve destination: {type(exc).__name__}"}
            if response.status_code in {301, 302, 303, 307, 308}:
                location = response.headers.get("location")
                if not location:
                    return {"resolved_url": current, "redirect_chain": chain, "status": "unresolved", "detail": "Redirect response did not include a Location header."}
                current = urljoin(current, location)
                continue
            # Any final HTTP response (even 403/404) means the destination was reached and identified.
            return {"resolved_url": current, "redirect_chain": chain, "status": "resolved", "detail": f"Redirect resolution completed (final HTTP {response.status_code})."}
    return {"resolved_url": current, "redirect_chain": chain, "status": "limit_exceeded", "detail": "Redirect limit exceeded."}
