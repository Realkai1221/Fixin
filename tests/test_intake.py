"""Guest inspection dispatch, privacy boundaries and browser protections."""

from io import BytesIO
import tempfile
from threading import BoundedSemaphore

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
import pytest

from fixin import intake
from fixin.analysis_errors import InvalidInput, Unavailable


URL = "/api/inspect"
ORIGIN = "http://127.0.0.1:8877"
CSV = "时间,电压\n0,2\n1,3\n".encode()
SERIES = dict(kind="series", text="", fields=[], warnings=[])


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    monkeypatch.setenv("FIXIN_DATABASE_URL", "sqlite:///:memory:")
    monkeypatch.setenv("FIXIN_DATA_DIR", str(tmp_path))
    from fixin.main import app, get_db, models

    def forbidden(*args, **kwargs):
        pytest.fail("Inspection must not contact a model, save uploads or use lab records")

    monkeypatch.setitem(app.dependency_overrides, get_db, lambda: forbidden())
    monkeypatch.setattr(models, "respond", forbidden)
    monkeypatch.setattr(tempfile, "TemporaryFile", forbidden)
    monkeypatch.setattr(intake, "inspect_data", forbidden)
    monkeypatch.setattr(intake, "inspect_image", forbidden)
    # Avoid running startup jobs, even if a previous test already imported the app.
    browser = TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN})
    try:
        yield browser
        assert not list(tmp_path.rglob("*"))
    finally:
        browser.close()


def test_guest_selects_columns_without_leaking_metadata(client, monkeypatch):
    calls = []
    chart = dict(x="时间", y="电压", points=[[0, 2], [1, 3]])

    def analyze(data, suffix, x, y):
        calls.append((data, suffix, x, y))
        return dict(SERIES, chart=chart, internal_filename="private.csv")

    monkeypatch.setattr(intake, "inspect_data", analyze)
    r = client.post(URL, files={"file": ("secret.01.CSV", CSV, "application/octet-stream")},
                    data={"x": "时间", "y": "电压"})
    assert r.status_code == 200
    assert r.headers["cache-control"] == "no-store"
    assert r.json() == dict(SERIES, chart=chart)
    assert calls == [(CSV, ".csv", "时间", "电压")]


def test_image_dispatch(client, monkeypatch):
    buf = BytesIO()
    Image.new("RGB", (16, 16)).save(buf, "PNG")
    image = buf.getvalue()
    result = dict(kind="image", instrument="scope", text="CH1", fields=[], warnings=[])
    seen = []
    monkeypatch.setattr(intake, "inspect_image", lambda b: seen.append(b) or result)
    r = client.post(URL, files={"file": ("screen.PNG", image)})
    assert r.json() == result
    assert seen == [image]


@pytest.mark.parametrize("headers,status", [
    ({"Origin": "https://other.invalid"}, 403),
    ({"Sec-Fetch-Site": "cross-site"}, 403),
    ({"Host": "other.invalid", "Origin": "http://other.invalid"}, 400),
])
def test_browser_protections(client, headers, status):
    r = client.post(URL, files={"file": ("data.csv", CSV)}, headers=headers)
    assert r.status_code == status


@pytest.mark.parametrize("filename,content,status", [
    ("unsupported.svg", b"<svg/>", 415), ("empty.txt", b"", 422),
    ("wrong.png", CSV, 422), ("wrong.webp", b"RIFF1234WAVE", 422), ("wrong.xlsx", CSV, 422),
])
def test_reject_before_analysis(client, filename, content, status):
    r = client.post(URL, files={"file": (filename, content)})
    assert r.status_code == status
    assert filename not in r.text


def test_unspooled_size_limit_and_slot_recovery(client, monkeypatch):
    limit = 5 * 1024 * 1024
    slots = BoundedSemaphore(1)
    monkeypatch.setattr(intake, "_slots", slots)
    calls = []
    monkeypatch.setattr(intake, "inspect_data", lambda b, *_: calls.append(len(b)) or SERIES)
    with slots:
        assert client.post(URL, files={"file": ("data.csv", CSV)}).status_code == 503
    for size, status in [(limit + 1, 413), (limit, 200)]:
        assert client.post(URL, files={"file": ("data.csv", b"1" * size)}).status_code == status
    assert calls == [limit]


@pytest.mark.parametrize("exc,status,verbatim", [
    (InvalidInput("无法读取列名。"), 422, True),
    (Unavailable("本机识别不可用。"), 503, True),
    (ValueError("未公开读数 123456"), 422, False),
    (RuntimeError("/private/sample"), 503, False),
    (OSError("private path"), 503, False),
])
def test_only_safe_error_details_returned(client, monkeypatch, exc, status, verbatim):
    def fail(*args):
        raise exc

    monkeypatch.setattr(intake, "inspect_data", fail)
    r = client.post(URL, files={"file": ("secret.csv", CSV)})
    assert r.status_code == status
    assert (str(exc) in r.json()["detail"]) is verbatim
    assert "secret.csv" not in r.text


def test_nonfinite_result_is_not_published(client, monkeypatch):
    result = dict(SERIES, chart=dict(x="t", y="V", points=[[0, float("inf")]]))
    monkeypatch.setattr(intake, "inspect_data", lambda *_: result)
    r = client.post(URL, files={"file": ("test.csv", CSV)})
    assert r.status_code == 503
    assert r.json()["detail"]


def test_nonlocal_host_rejected_even_if_global_host_check_allows_it():
    app = FastAPI()
    app.include_router(intake.router)
    with TestClient(app, base_url="https://lab.invalid") as browser:
        r = browser.post(URL, files={"file": ("readings.csv", CSV)})
        assert r.status_code == 403
