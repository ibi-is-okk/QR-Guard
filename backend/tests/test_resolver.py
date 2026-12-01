import httpx
import pytest
from app import resolver


@pytest.mark.asyncio
async def test_redirect_to_loopback_is_blocked(monkeypatch):
    original_client = httpx.AsyncClient
    async def handler(request):
        return httpx.Response(302, headers={"Location": "http://127.0.0.1/private"}, request=request)
    def client_factory(*args, **kwargs):
        return original_client(*args, transport=httpx.MockTransport(handler), **kwargs)
    def host_check(host):
        if host == "127.0.0.1":
            raise resolver.UnsafeDestination("private host blocked")
    monkeypatch.setattr(resolver.httpx, "AsyncClient", client_factory)
    monkeypatch.setattr(resolver, "validate_public_host", host_check)
    with pytest.raises(resolver.UnsafeDestination):
        await resolver.resolve_url("https://public.example")


@pytest.mark.asyncio
async def test_head_403_falls_back_to_get_and_resolves(monkeypatch):
    original_client = httpx.AsyncClient
    seen = []
    async def handler(request):
        seen.append((request.method, request.headers.get("user-agent", "")))
        if request.method == "HEAD":
            return httpx.Response(403, request=request)
        return httpx.Response(200, content=b"<html>ok</html>", request=request)
    def client_factory(*args, **kwargs):
        return original_client(*args, transport=httpx.MockTransport(handler), **kwargs)
    monkeypatch.setattr(resolver.httpx, "AsyncClient", client_factory)
    monkeypatch.setattr(resolver, "validate_public_host", lambda host: None)
    result = await resolver.resolve_url("https://www.wikipedia.org")
    assert [method for method, _ in seen] == ["HEAD", "GET"]
    assert all(agent.startswith("Mozilla/5.0") for _, agent in seen)
    assert result["status"] == "resolved"
    assert result["resolved_url"] == "https://www.wikipedia.org"
    assert "HTTP 200" in result["detail"]
