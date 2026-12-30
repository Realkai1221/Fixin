"""Loopback speech boundary checks using silence and a fake transcription helper."""
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from fixin import dictation


URL = "/api/dictation"
ORIGIN = "http://127.0.0.1:8877"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    monkeypatch.setenv("FIXIN_DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("FIXIN_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("FIXIN_DICTATION", raising=False)
    from fixin.main import app, get_db, models

    def forbidden(*args, **kwargs):
        pytest.fail("Unexpected helper, model or database call")

    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: forbidden())
    monkeypatch.setattr(models, "respond", forbidden)
    monkeypatch.setattr(dictation, "build_helper", forbidden)
    monkeypatch.setattr(dictation, "_run", forbidden)
    # Keep the real middleware but skip unrelated database initialization.
    browser = TestClient(app, base_url=ORIGIN, headers={
        "Origin": ORIGIN, "Content-Type": "application/octet-stream"
    })
    try:
        yield browser
        assert not list(tmp_path.rglob("*"))
    finally:
        browser.close()


@pytest.mark.parametrize("language,size", [("zh-CN", 32_000), ("en-US", 960_000)])
def test_clip_boundaries_and_no_cache(client, monkeypatch, language, size):
    calls = []

    def transcribe(option, data=b""):
        if option == "--languages":
            return "en-US zh-CN unsupported"
        calls.append((option, data))
        return "2 Vpp"

    monkeypatch.setattr(dictation, "_run", transcribe)
    assert set(client.get(URL).json()["languages"]) == {"zh-CN", "en-US"}
    clip = bytes(size)
    response = client.post(URL, params={"language": language}, content=clip)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"text": "2 Vpp"}
    assert calls == [(language, clip)]


@pytest.mark.parametrize("size,headers,language,status", [
    (32_000, {"Origin": "https://other.invalid"}, "en-US", 403),
    (32_000, {"Content-Type": "audio/wav"}, "zh-CN", 415),
    (32_000, {}, "unsupported", 422),
    (31_998, {}, "en-US", 413),
    (32_001, {}, "en-US", 413),
    (960_002, {}, "zh-CN", 413),
    (32_002, {"Content-Length": "32000"}, "zh-CN", 413),
    (32_000, {"Content-Length": "32002"}, "zh-CN", 422),
])
def test_invalid_audio_never_reaches_transcriber(client, size, headers, language, status):
    response = client.post(URL, params={"language": language}, content=bytes(size), headers=headers)
    assert response.status_code == status


def test_disabled_and_nonlocal(client, monkeypatch):
    # The independent endpoint gate also applies if an admin allows extra app hosts.
    remote = SimpleNamespace(url=SimpleNamespace(hostname="lab.example"))
    assert not dictation._local(remote)
    monkeypatch.setenv("FIXIN_DICTATION", "off")
    assert client.get(URL).json() == {"languages": []}
    assert client.post(URL + "?language=en-US", content=bytes(32_000)).status_code == 403


def test_empty_and_excess_transcripts_are_discarded(client, monkeypatch):
    for transcript in ("", "超" * 901):
        monkeypatch.setattr(dictation, "_run", lambda option, data: transcript)
        response = client.post(URL + "?language=zh-CN", content=bytes(32_000))
        assert response.status_code == 422
        assert "text" not in response.json()
        assert "超" * 901 not in response.text
