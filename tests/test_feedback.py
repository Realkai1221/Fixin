"""A self-report is private until its author consents and a reviewer approves."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

ORIGIN = "http://127.0.0.1:8877"
QUESTION = {"instrument": "awg", "model": "AWG5000", "question": "2 Vpp 实测 4 Vpp"}
ASK = {**QUESTION, "setup": "yes", "load": "high"}
FEEDBACK = "/api/feedback"
TICKETS = "/api/tickets"


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def library_ids(client):
    return {row["id"] for row in ok(client.get("/api/library"))["records"]}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'feedback.db'}"
    monkeypatch.setenv("FIXIN_DATABASE_URL", url)
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    from fixin import auth, library
    from fixin.db import Base, get_db
    from fixin.main import app

    engine = create_engine(url)
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        library.load_sources(db)

    def local_db():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, local_db)
    clients = [TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN},
                          client=(f"127.0.0.{i}", 50000)) for i in range(41, 45)]
    auth.recent_attempts.cache_clear()
    try:
        for client, name in zip(clients, ("Reviewer", "Reporter", "Other")):
            ok(client.post("/api/register", json={"name": name, "password": str(uuid4())}))
        yield clients
    finally:
        for client in clients:
            client.close()
        engine.dispose()
        auth.recent_attempts.cache_clear()


def report(client, **fields):
    answer = ok(client.post("/api/ask", json=ASK))
    assert answer["kind"] == "guide"
    data = {**QUESTION, "feedback_token": answer["feedback_token"], "request_id": str(uuid4()),
            "outcome": "solved", "context": "示例工况", "attempts": "尝试切换显示", "solution": "核对设置",
            "evidence": "自述复测结果", **fields}
    return data, answer["sources"][0]


def test_receipt_privacy_and_outcome_desk(lab):
    reviewer, reporter, other, guest = lab
    data, source = report(guest)
    assert guest.post(FEEDBACK, json=data).status_code == 401
    assert guest.get(FEEDBACK + "/mine").status_code == 401
    ok(guest.post("/api/register", json={"name": "New", "password": str(uuid4())}))
    row = ok(guest.post(FEEDBACK, json=data))["feedback"]
    assert not row["share"] and row["ticket_id"] is None
    assert row["answer_kind"] == "guide" and row["source_id"] == source["id"]
    assert row["source_title"] == source["title"]
    assert ok(guest.post(FEEDBACK, json=data))["feedback"] == row
    for change in ({"outcome": "partial"}, {"request_id": str(uuid4())}):
        assert guest.post(FEEDBACK, json={**data, **change}).status_code == 409
    assert other.post(FEEDBACK, json=data).status_code == 409
    assert guest.get(FEEDBACK).status_code == 403
    assert ok(guest.get(FEEDBACK + "/mine")) == {"items": [row], "total": 1}
    assert ok(other.get(FEEDBACK + "/mine")) == {"items": [], "total": 0}

    for outcome in ("partial", "unresolved"):
        signed, _ = report(reporter, outcome=outcome)
        if outcome == "partial":
            signed["request_id"] = data["request_id"]  # Each user has their own request namespace.
        assert other.post(FEEDBACK, json=signed).status_code == 403
        ok(reporter.post(FEEDBACK, json=signed))
    desk = ok(reviewer.get(FEEDBACK, params={"outcome": "solved"}))
    assert desk["counts"] == {"solved": 1, "partial": 1, "unresolved": 1}
    assert desk["total"] == 1 and desk["items"] == [row]
    assert "feedback_token" not in row and "reporter_id" not in row
    assert all(row[k] == data[k] for k in (*QUESTION, "context", "attempts", "solution", "evidence"))
    page = ok(reviewer.get(FEEDBACK, params={"offset": 1, "limit": 1}))
    assert page["total"] == 3 and len(page["items"]) == 1
    for params in ({"offset": -1}, {"limit": 101}, {"outcome": "verified"}):
        assert reviewer.get(FEEDBACK, params=params).status_code == 422
    assert not ok(reviewer.get(TICKETS))["tickets"]
    assert data["evidence"] not in str(ok(other.get("/api/library")))


def test_invalid_or_expired_report_cannot_be_recorded(lab, monkeypatch):
    from fixin import feedback

    reviewer, reporter, _, _ = lab
    data, _ = report(reporter)
    for change in ({"feedback_token": data["feedback_token"] + "x"}, {"question": "其他问题"},
                   {"model": "AWG7000"}, {"instrument": "scope"}, {"source_id": "forged"},
                   {"evidence": "x" * 2001}, {"share": "true"}, {"outcome": "verified"}):
        assert reporter.post(FEEDBACK, json={**data, **change}).status_code == 422
    monkeypatch.setattr(feedback, "_TTL", -1)
    expired, _ = report(reporter)
    assert reporter.post(FEEDBACK, json=expired).status_code == 422
    assert ok(reviewer.get(FEEDBACK))["total"] == 0


def test_no_credit_for_clarification_or_safety_stop(lab):
    _, reporter, _, _ = lab
    for question in (QUESTION, {**QUESTION, "question": "仪器出现火花"}):
        assert not ok(reporter.post("/api/ask", json=question))["feedback_token"]
    referred = ok(reporter.post("/api/ask", json={**ASK, "load": "unknown"}))
    data = {**QUESTION, "request_id": str(uuid4()), "outcome": "unresolved",
            "feedback_token": referred["feedback_token"]}
    row = ok(reporter.post(FEEDBACK, json=data))["feedback"]
    assert row["answer_kind"] == "refer" and not row["source_id"] and not row["source_title"]


def test_retry_after_restart_returns_existing_feedback_without_resubmitting(lab, monkeypatch):
    from fixin import feedback

    _, reporter, _, _ = lab
    saved, _ = report(reporter, share=True)
    unused, _ = report(reporter)
    row = ok(reporter.post(FEEDBACK, json=saved))["feedback"]
    path = f"{FEEDBACK}/{row['id']}/revoke-share"
    revoked = ok(reporter.post(path, json={}))["feedback"]
    monkeypatch.setattr(feedback, "_KEY", uuid4().bytes)
    assert ok(reporter.post(FEEDBACK, json=saved))["feedback"] == revoked
    assert reporter.post(FEEDBACK, json=unused).status_code == 422
    assert ok(reporter.get(FEEDBACK + "/mine"))["total"] == 1


def test_feedback_consent_before_drafting(lab):
    reviewer, reporter, other, _ = lab
    for share in (False, True):
        data, _ = report(reporter, share=share)
        row = ok(reporter.post(FEEDBACK, json=data))["feedback"]
        path = f"{FEEDBACK}/{row['id']}"
        if share:
            assert other.post(path + "/revoke-share", json={}).status_code == 404
            revoked = ok(reporter.post(path + "/revoke-share", json={}))["feedback"]
            assert not revoked["share"] and revoked["revoked_at"]
            assert ok(reporter.post(FEEDBACK, json=data))["feedback"] == revoked
            link = {**QUESTION, "request_id": str(uuid4()), "feedback_id": row["id"], "share": True}
            assert reporter.post(TICKETS, json=link).status_code == 409
        assert reviewer.post(path + "/draft", json={}).status_code == 409
    assert not ok(reviewer.get(TICKETS))["tickets"]


def test_withdrawal_while_drafting_rolls_back_the_entire_transfer(lab, monkeypatch):
    from fixin import workflow

    reviewer, reporter, _, _ = lab
    data, _ = report(reporter, share=True)
    row = ok(reporter.post(FEEDBACK, json=data))["feedback"]
    path = f"{FEEDBACK}/{row['id']}"
    link = workflow._link_feedback

    def withdraw_before_link(db, ticket, feedback):
        # The engineer has read the grant but has not written the new ticket.
        ok(reporter.post(path + "/revoke-share", json={}))
        link(db, ticket, feedback)

    monkeypatch.setattr(workflow, "_link_feedback", withdraw_before_link)
    assert reviewer.post(path + "/draft", json={}).status_code == 409
    assert not ok(reviewer.get(TICKETS))["tickets"]
    after = ok(reporter.get(FEEDBACK + "/mine"))["items"][0]
    assert not after["share"] and after["ticket_id"] is None


@pytest.mark.parametrize("via_draft", [True, False])
def test_link_review_and_irreversible_revocation(lab, via_draft):
    reviewer, reporter, other, guest = lab
    data, _ = report(reporter, share=True)
    row = ok(reporter.post(FEEDBACK, json=data))["feedback"]
    path = f"{FEEDBACK}/{row['id']}"
    link = {**QUESTION, "request_id": str(uuid4()), "feedback_id": row["id"], "share": True}
    if via_draft:
        assert reporter.post(path + "/draft", json={}).status_code == 403
        credentials = {"name": "Engineer", "password": str(uuid4())}
        engineer = ok(guest.post("/api/register", json=credentials))["user"]
        ok(reviewer.patch("/api/users/" + engineer["id"], json={"role": "engineer"}))
        ok(guest.post("/api/login", json=credentials))
        assert ok(guest.get(FEEDBACK))["items"] == [row]
        ticket = ok(guest.post(path + "/draft", json={}))["ticket"]
        ok(guest.post("/api/logout"))
        assert ticket["status"] == "draft" and ticket["history"][0]["action"] == "feedback-draft"
        assert ticket["draft"]["scope"] == data["context"]
        assert ticket["draft"]["evidence"] == data["evidence"]
    else:
        assert other.post(TICKETS, json=link).status_code == 404
        for change in ({"instrument": "scope"}, {"model": "AWG7000"}, {"question": "其他问题"}):
            assert reporter.post(TICKETS, json={**link, **change}).status_code == 422
        ticket = ok(reporter.post(TICKETS, json=link))["ticket"]
        assert ok(reporter.post(TICKETS, json=link))["ticket"]["id"] == ticket["id"]
    url = f"{TICKETS}/{ticket['id']}"
    assert reviewer.post(path + "/draft", json={}).status_code == 409
    assert reporter.post(TICKETS, json={**link, "request_id": str(uuid4())}).status_code == 409
    assert ok(reporter.get(url))["ticket"]["feedback"]["source_id"] == row["source_id"]
    assert ok(reviewer.get(FEEDBACK))["items"][0]["ticket_id"] == ticket["id"]
    case_id = "case-" + ticket["id"]
    assert case_id not in library_ids(other)
    approval = {"action": "approve", "revision": ticket["revision"],
                "draft": {"scope": "示例工况", "solution": "已检查", "evidence": "复测记录"}}
    approved = ok(reviewer.post(url + "/review", json=approval))["ticket"]
    assert case_id in library_ids(other) and case_id not in library_ids(guest)
    revision = {"revision": approved["revision"]}
    assert reviewer.post(url + "/revoke-share", json=revision).status_code == 403
    if via_draft:
        ok(reporter.post(path + "/revoke-share", json={}))
    else:
        assert reporter.post(url + "/revoke-share", json={"revision": ticket["revision"]}).status_code == 409
        ok(reporter.post(url + "/revoke-share", json=revision))
        assert not ok(reporter.post(TICKETS, json=link))["ticket"]["share"]
    after = ok(reporter.get(url))["ticket"]
    assert not after["share"] and after["status"] == "approved"
    assert after["history"][-1]["action"] == "revoke-share"
    assert not ok(reporter.get(FEEDBACK + "/mine"))["items"][0]["share"]
    assert case_id not in library_ids(other)
