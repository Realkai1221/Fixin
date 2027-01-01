"""No Internet required. Exercise the actual bounded response stream and gate."""

import asyncio
import gzip
import logging
import zlib

import httpx
import pytest

from fixin import research_net as net


@pytest.fixture(autouse=True)
def reset_gate(monkeypatch):
    monkeypatch.setattr(net, "_throttle", net._Throttle())


def serve(monkeypatch, body=b"{}", status=200, headers=None):
    requests = []

    async def handle(self, request):
        requests.append(request)
        if isinstance(body, Exception):
            raise body
        return httpx.Response(status, stream=httpx.ByteStream(body), headers=headers)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    return requests


def fetch(url=net.CROSSREF, params=None, headers=None):
    return asyncio.run(net.get_json(url, params or {"q": "probe"}, headers))


def test_fixed_urls_header_boundary_and_no_query_logging(monkeypatch, caplog):
    observed = serve(monkeypatch)
    with pytest.raises(net.ResearchError):
        fetch("https://other.example/")
    with pytest.raises(net.ResearchError):
        fetch(headers={"X-Subscription-Token": "fake-token"})
    with pytest.raises(net.ResearchError):
        fetch(net.BRAVE, headers={"Cookie": "session"})
    assert not observed
    with caplog.at_level(logging.INFO):
        assert fetch(net.BRAVE, {"q": "sample-keyword"}, {"X-Subscription-Token": "fake-token"}) == {}
    assert len(observed) == 1
    assert observed[0].headers["X-Subscription-Token"] == "fake-token"
    assert "Cookie" not in observed[0].headers
    assert "sample-keyword" not in caplog.text and "fake-token" not in caplog.text


@pytest.mark.parametrize("status, body, coding, expected", [
    (302, b"{}", "identity", 502), (401, b"reflected-terms", "identity", 502),
    (429, b"{}", "identity", 429), (200, b"[]", "identity", 502),
    (200, b"not JSON", "identity", 502), (200, b"{}", "unknown", 502),
    (200, b"bad gzip", "gzip", 502), (200, b" " * 130 + b"{}", "identity", 502),
    (200, gzip.compress(b" " * 130 + b"{}"), "gzip", 502),
    (200, gzip.compress(b"{}")[:-1], "gzip", 502),
    (200, httpx.ConnectError("reflected-terms"), "identity", 502),
    (200, httpx.ReadTimeout("reflected-terms"), "identity", 504),
])
def test_failure_closes_gate_and_no_error_echo(monkeypatch, status, body, coding, expected):
    monkeypatch.setattr(net, "_MAX_BYTES", 128)
    seen = serve(monkeypatch, body, status, {"Content-Encoding": coding, "Location": "https://other.example/"})
    with pytest.raises(net.ResearchError) as exc:
        fetch()
    assert exc.value.status == expected and "reflected-terms" not in str(exc.value)
    assert len(seen) == 1 and not net._throttle.busy


@pytest.mark.parametrize("encoding,compress", [("gzip", gzip.compress), ("deflate", zlib.compress)])
def test_compressed_valid_json(monkeypatch, encoding, compress):
    serve(monkeypatch, compress(b'{"results":[]}'), headers={"Content-Encoding": encoding})
    assert fetch() == {"results": []}


def test_provider_cooldowns(monkeypatch):
    now = [10.0]
    # Keep the event loop's clock intact.
    from types import SimpleNamespace
    monkeypatch.setattr(net, "time", SimpleNamespace(monotonic=lambda: now[0], time=lambda: 60))
    seen = serve(monkeypatch, b'{"backoff":5}')
    fetch(net.STACK_EXCHANGE, {"site": "physics", "q": "Probe offset"})
    now[0] += 2
    with pytest.raises(net.ResearchError) as exc:
        fetch(net.STACK_EXCHANGE, {"site": "electronics", "q": "other"})
    assert exc.value.retry_after == 3
    fetch(net.CROSSREF)
    with pytest.raises(net.ResearchError) as exc:
        fetch(net.CROSSREF)
    assert exc.value.retry_after == 1
    now[0] += 4
    with pytest.raises(net.ResearchError) as exc:
        fetch(net.STACK_EXCHANGE, {"q": " probe   OFFSET ", "site": "physics"})
    assert exc.value.retry_after == 54
    assert len(seen) == 2
    now[0] += 55
    serve(monkeypatch, b'{"quota_remaining":0}')
    fetch(net.STACK_EXCHANGE, {"site": "physics", "q": "probe offset"})
    with pytest.raises(net.ResearchError) as exc:
        fetch(net.STACK_EXCHANGE)
    assert exc.value.retry_after == 86_340


def test_single_flight_and_retry_after(monkeypatch):
    requests = serve(monkeypatch, status=429, headers={"Retry-After": "20"})
    net._throttle.start(net.CROSSREF, {})
    with pytest.raises(net.ResearchError) as blocked:
        fetch()
    assert blocked.value.status == 429 and not requests
    with pytest.raises(net.ResearchError) as denied:
        fetch(net.EUROPE_PMC)
    assert denied.value.status == 429 and denied.value.retry_after == 20
    with pytest.raises(net.ResearchError) as cooldown:
        fetch(net.EUROPE_PMC, {"query": "different"})
    assert 0 < cooldown.value.retry_after <= 20 and len(requests) == 1
