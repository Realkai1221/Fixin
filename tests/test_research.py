"""Opt-in, outbound boundary and source attribution for the research endpoints."""

from datetime import datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

PATH = "/api/research"
QUERY = {"query": "probe calibration", "kind": "paper", "consent": True}


@pytest.fixture
def lab(monkeypatch, tmp_path):
    monkeypatch.setenv("FIXIN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FIXIN_RESEARCH", "on")
    monkeypatch.delenv("FIXIN_BRAVE_API_KEY", raising=False)
    from fixin import research

    async def no_egress(*args, **kwargs):
        pytest.fail("unexpected outgoing request")

    monkeypatch.setattr(research.research_net, "get_json", no_egress)
    app = FastAPI()
    app.include_router(research.router)
    app.dependency_overrides[research.auth.optional_user] = lambda: None
    with TestClient(app) as client:
        yield client, research


def test_consent_and_data_minimization(lab, monkeypatch):
    client, research = lab
    assert not research._PRIVATE.search("serial port S/N ratio")
    providers = client.get(PATH + "/providers").json()
    active = {p["id"] for p in providers["providers"] if p["available"]}
    assert active == {"crossref", "europepmc", "electronics", "physics"}
    assert providers["max_length"] == 160
    for body in (
        {"query": "probe", "kind": "paper"},
        {**QUERY, "consent": False}, {**QUERY, "consent": "true"}, {**QUERY, "consent": 1},
        {**QUERY, "provider": "electronics"}, {**QUERY, "provider": "other"},
        {**QUERY, "observations": []}, {**QUERY, "question": "raw notes"},
        {**QUERY, "url": "https://other.example/"}, {**QUERY, "headers": {}},
    ):
        assert client.post(PATH, json=body).status_code == 422
    for query in ("    ", "a", "x" * 161, "x\ny", "x\u202ey", "\u2800\u2800", "user＠lab.example",
                  "https://lab.example", "139 1234 5678", "192.0.2.20", "SN: device-999",
                  "token=private", "access_token=abc123", "serial abc123", "sk-proj-1234abcd", "/home/lab/records.csv", "API KEY: abc"):
        assert client.post(PATH, json={**QUERY, "query": query}).status_code == 422
    monkeypatch.setenv("FIXIN_RESEARCH", "off")
    assert not any(p["available"] for p in client.get(PATH + "/providers").json()["providers"])
    assert client.post(PATH, json=QUERY).status_code == 403


def test_only_keywords_leave_and_only_metadata_returns(lab, monkeypatch):
    client, research = lab
    net = research.research_net
    observed = []

    async def provider(url, params, headers=None):
        observed.append((url, params, headers))
        row = {"title": ["Measurement"], "DOI": "10.1234/test", "abstract": "never display"}
        return {"message": {"items": [row, row]}}

    monkeypatch.setattr(net, "get_json", provider)
    client.cookies.set("local_cookie", "private")
    reply = client.post(PATH, json={**QUERY, "query": "  50 Ω probe  "}, headers={"X-Notes": "private"})
    assert reply.status_code == 200
    assert len(observed) == 1 and observed[0][0] == net.CROSSREF
    assert observed[0][1]["query.title"] == "50 Ω probe" and observed[0][2] is None
    assert "private" not in str(observed)
    data = reply.json()
    assert datetime.fromisoformat(data["retrieved_at"]).tzinfo is not None
    assert data["results"] == [{"title": "Measurement", "url": "https://doi.org/10.1234/test",
                               "doi": "10.1234/test", "origin": "paper", "tier": 2, "provider": "Crossref"}]
    assert "never display" not in reply.text and "probe" not in reply.text


def test_safe_browser_links_and_result_limits(lab):
    _, research = lab
    links = ("http://other.example/x", "javascript:alert(1)", "https://user@host.example/",
             "https://1234/", "https://localhost/", "https://lab.local/", "https://x.example:444/",
             "https://[::1]/", "https://x.example/?token=abc", "https://lab.home", "https://0x7f000001", "https://x.example\\@bad.example/",
             "https://x.example/\n", "https://x.example/" + "z" * 2048)
    rows = [{"title": "fake", "url": url} for url in links]
    rows += [{"title": "valid", "url": f"https://public.example/{i}", "raw": "private"}
             for i in range(8) for _ in range(2)]
    assert research._leads("crossref", rows) == []
    leads = research._leads("brave", rows)
    assert len(leads) == len({item["url"] for item in leads}) == 6
    assert all(item["title"] == "valid" and "raw" not in item for item in leads)


def test_paid_search_auth_and_display_only(lab, monkeypatch):
    client, research = lab
    body = {**QUERY, "provider": "brave", "kind": "web"}
    monkeypatch.setenv("FIXIN_BRAVE_API_KEY", "fake-key")
    assert "fake-key" not in client.get(PATH + "/providers").text
    assert client.post(PATH, json=body).status_code == 401
    client.app.dependency_overrides[research.auth.optional_user] = lambda: object()
    monkeypatch.delenv("FIXIN_BRAVE_API_KEY")
    assert client.post(PATH, json=body).status_code == 503
    monkeypatch.setenv("FIXIN_BRAVE_API_KEY", "fake-key")

    async def provider(url, params, headers=None):
        assert url == research.research_net.BRAVE and headers == {"X-Subscription-Token": "fake-key"}
        return {"web": {"results": [{"url": "https://public.example/page", "title": "Probe"}]}}

    monkeypatch.setattr(research.research_net, "get_json", provider)
    reply = client.post(PATH, json=body)
    assert "fake-key" not in reply.text
    item = reply.json()["results"][0]
    assert item["display_only"] and item["tier"] == 3 and item["origin"] == "web"


def test_provider_error_keeps_backoff(lab, monkeypatch):
    client, research = lab

    async def provider(*args):
        raise research.research_net.ResearchError("稍后重试。", 429, 27)

    monkeypatch.setattr(research.research_net, "get_json", provider)
    reply = client.post(PATH, json=QUERY)
    assert reply.status_code == 429 and reply.headers["Retry-After"] == "27"
    assert reply.json() == {"detail": "稍后重试。"}
