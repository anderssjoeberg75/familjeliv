import httpx
import pytest

from app import external


def test_get_json_returns_body(monkeypatch):
    monkeypatch.setattr(external, "_transport", httpx.MockTransport(lambda req: httpx.Response(200, json={"ok": 1})))
    assert external.get_json("https://example.test/x", {"a": "b"}) == {"ok": 1}


def test_get_json_sends_params(monkeypatch):
    seen = {}

    def handler(req):
        seen["url"] = str(req.url)
        return httpx.Response(200, json=[])
    monkeypatch.setattr(external, "_transport", httpx.MockTransport(handler))
    external.get_json("https://example.test/x", {"name": "Linköping"})
    assert "name=Link%C3%B6ping" in seen["url"]


def test_non_200_raises(monkeypatch):
    monkeypatch.setattr(external, "_transport", httpx.MockTransport(lambda req: httpx.Response(503)))
    with pytest.raises(external.ExternalError):
        external.get_json("https://example.test/x")


def test_open_meteo_error_body_raises(monkeypatch):
    """Open-Meteo answers its rate limit with {"error": true, "reason": ...}."""
    body = {"error": True, "reason": "Daily API request limit exceeded. Please try again tomorrow."}
    monkeypatch.setattr(external, "_transport", httpx.MockTransport(lambda req: httpx.Response(429, json=body)))
    with pytest.raises(external.ExternalError, match="limit"):
        external.get_json("https://example.test/x")


def test_network_error_raises(monkeypatch):
    def handler(req):
        raise httpx.ConnectError("nope")
    monkeypatch.setattr(external, "_transport", httpx.MockTransport(handler))
    with pytest.raises(external.ExternalError):
        external.get_json("https://example.test/x")


def test_cache_expires(monkeypatch):
    from app import cache
    cache.clear()
    t = [1000.0]
    monkeypatch.setattr(cache, "_clock", lambda: t[0])
    calls = []
    load = lambda: calls.append(1) or len(calls)
    assert cache.get_or_load("k", 60, load) == 1
    assert cache.get_or_load("k", 60, load) == 1
    t[0] += 61
    assert cache.get_or_load("k", 60, load) == 2
