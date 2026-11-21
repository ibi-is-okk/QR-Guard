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
