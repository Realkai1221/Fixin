"""Exercise the browser API with independent sessions and an isolated lab."""

from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


ORIGIN = "http://127.0.0.1:8877"
PASSWORD = "test-only-passphrase"


@pytest.fixture
def lab(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'lab.db'}"
    monkeypatch.setenv("FIXIN_DATABASE_URL", url)
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    from fixin.db import Base, get_db
    from fixin.main import app

    # Override an already-imported engine too. No startup job reads the user's lab.
    engine = create_engine(url)
    Base.metadata.create_all(engine)

    def test_db():
        with Session(engine) as session:
            yield session

    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    clients = [
        TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=(f"127.0.0.{i}", 50000))
        for i in (21, 22, 23)
    ]
    try:
        yield *clients, engine
    finally:
        for client in clients:
            client.close()
        engine.dispose()


def register(client, name):
    response = client.post("/api/register", json={"name": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return response.json()["user"]


def test_optional_assets_and_citations(lab, tmp_path, monkeypatch):
    """Exercise both installation states without any licensed fixture files."""
    from pypdf import PdfWriter
    from fixin import library, main

    reader, _, _, engine = lab
    pdf = tmp_path / "manuals" / "scope.pdf"
    pdf.parent.mkdir()
    with Session(engine) as db:
        library.load_sources(db)
    monkeypatch.setattr(library, "DATA", tmp_path)
    monkeypatch.setattr(main, "DATA", tmp_path)
    monkeypatch.setattr(main, "manual_text", {"scope": ["", "Probe compensation"]})
    query = {"q": "probe compensation", "instrument": "scope"}
    records = reader.get("/api/library").json()["records"]
    assert not any(r.get("image") or r.get("local_pdf") for r in records)
    assert all(r["source_url"] and r["pdf_page"] for r in records if r["kind"] == "manual")
    assert reader.get("/api/info").json()["pages"] == {}
    assert reader.get("/api/manuals/search", params=query).json()["matches"] == []
    assert reader.get("/manuals/scope.pdf").status_code == 404

    writer = PdfWriter()
    for _ in range(2):
        writer.add_blank_page(width=72, height=72)
    writer.write(pdf)
    assert reader.get("/manuals/scope.pdf").content == pdf.read_bytes()
    assert reader.get("/api/info").json()["pages"] == {"scope": 2}
    matches = reader.get("/api/manuals/search", params=query).json()["matches"]
    assert [(m["document"], m["page"]) for m in matches] == [("scope", 2)]
    other = {**query, "instrument": "awg"}
    assert reader.get("/api/manuals/search", params=other).json()["matches"] == []
    manuals = [r for r in reader.get("/api/library").json()["records"] if r["kind"] == "manual"]
    assert manuals and all(r["local_pdf"] == (r["instrument"] == "scope") for r in manuals)


def test_draft_and_attachment_privacy(lab):
    from io import BytesIO
    from PIL import Image
    owner, student, other, _ = lab
    register(owner, "Lab owner")
    register(student, "Student")
    register(other, "Other")
    data = dict(request_id=str(uuid4()), instrument="scope", model="Test123",
                question="波形异常", transcript="助手：建议更换探头。\n尝试：重启无效\n条件：10X\n复测：待确认")
    ticket = student.post("/api/tickets",json=data).json()["ticket"]
    draft = ticket["draft"]
    assert draft["scope"] == "10X" and draft["attempts"] == "重启无效"
    assert not draft["solution"] and not draft["evidence"]
    url = "/api/tickets/" + ticket["id"]
    assert student.post(url+"/extract",json={"revision":1}).status_code == 403
    assert owner.post(url+"/extract",json={"revision":1}).json()["draft"] == draft
    out = BytesIO()
    Image.new("RGB",(6,6)).save(out,format="PNG")
    post = student.post(url+"/attachments",data={"revision":1},files={"file":("private.png",out.getvalue())})
    attachment = post.json()["attachment"]
    assert "private.png" not in str(attachment)
    assert owner.get(attachment["url"]).headers["content-type"] == "image/png"
    assert other.get(attachment["url"]).status_code == 404
    assert owner.post(url+"/review",json={"action":"approve","revision":1}).status_code == 409
    assert student.post(url+"/attachments",files={"file":("invalid.png",b"invalid")}).status_code == 422


def test_follow_up_retest_and_shared_summary(lab):
    owner, student, other, _ = lab
    register(owner,"Reviewer")
    register(student,"Reporter")
    register(other,"Other")
    ticket = student.post("/api/tickets", json={
        "request_id":str(uuid4()), "instrument":"dmm", "model":"Test100",
        "question":"读取失败", "context":"测试环境", "share":True,
    }).json()["ticket"]
    path = "/api/tickets/" + ticket["id"]
    request = {"revision":1, "message":"内部项目代号 XZY。请记录重试结果。"}
    assert other.post(path+"/notes",json=request).status_code == 404
    assert owner.post(path+"/notes",json=request).status_code == 200
    assert student.post(path+"/notes",json=request).status_code == 409
    reply = {"revision":2,"message":"修复：启用读取开关。\n复测：重复 5 次均正常。"}
    assert student.post(path+"/notes",json=reply).status_code == 200
    draft = owner.post(path+"/extract",json={"revision":3}).json()["draft"]
    assert draft["evidence"] == "重复 5 次均正常。"
    assert owner.post(path+"/review",json={"action":"approve","revision":3,"draft":draft}).status_code == 200
    shared = other.get("/api/library").json()["records"][0]
    assert shared["answer"] == draft["solution"] and "XZY" not in str(shared)
    assert student.post(path+"/notes",json={**request,"revision":4}).status_code == 409


def test_permissions_and_session_revocation(lab):
    owner, member, guest, _ = lab
    assert owner.get("/api/me").json() == {"needs_setup": True, "user": None}
    assert guest.get("/api/tickets").status_code == 401
    admin = register(owner, "Lab owner")
    assert admin["role"] == "admin"
    assert not guest.get("/api/me").json()["needs_setup"]
    user = register(member, "Engineer")
    assert user["role"] == "user"
    assert member.get("/api/users").status_code == 403
    role_url = f"/api/users/{user['id']}"
    assert member.patch(role_url, json={"role": "engineer"}).status_code == 403
    assert owner.patch(f"/api/users/{admin['id']}", json={"role": "user"}).status_code == 403
    assert owner.patch(role_url, json={"role": "engineer"}).status_code == 200
    assert member.get("/api/me").json()["user"] is None

    login = member.post("/api/login", json={"name": user["name"], "password": PASSWORD})
    assert login.json()["user"]["role"] == "engineer"
    assert member.get("/api/users").status_code == 403
    guest.cookies.update(member.cookies)
    assert member.post("/api/logout").status_code == 200
    assert guest.get("/api/tickets").status_code == 401


@pytest.mark.parametrize("share", [False, True])
def test_review_consent_and_withdrawal(lab, share):
    from fixin.workflow import published

    owner, student, other, engine = lab
    register(owner, "Lab owner")
    register(student, "Reporter")
    register(other, "Other student")
    data = {
        "request_id": str(uuid4()), "instrument": "awg", "model": "AWG5000",
        "question": "Why is my measured amplitude double?",
        "context": "50 Ω nominal, 1 MΩ input", "transcript": "private-lab-notes",
        "share": share,
    }
    ticket = student.post("/api/tickets", json=data).json()["ticket"]
    path = f"/api/tickets/{ticket['id']}"
    review = path + "/review"

    assert student.post("/api/tickets", json=data).json()["ticket"] == ticket
    assert student.post("/api/tickets", json={**data, "share": not share}).status_code == 409
    assert len(owner.get("/api/tickets").json()["tickets"]) == 1
    assert other.get("/api/tickets").json()["tickets"] == []
    assert other.get(path).status_code == 404
    decision = {"action": "approve", "revision": ticket["revision"]}
    assert student.post(review, json=decision).status_code == 403
    assert owner.post(review, json=decision).status_code == 422

    edits = {"solution": "Check effective load", "evidence": "2 Vpp nominal, 4 Vpp observed"}
    change = {"action": "draft", "revision": ticket["revision"], "draft": edits}
    draft = owner.post(review, json=change).json()["ticket"]
    assert draft["status"] == "draft"
    assert owner.post(review, json=decision).status_code == 409
    with Session(engine) as db:
        assert published(db) == []

    approved = owner.post(review, json={"action": "approve", "revision": draft["revision"]}).json()["ticket"]
    assert approved["status"] == "approved"
    assert approved["transcript"] == data["transcript"]
    assert student.post("/api/tickets", json=data).json()["ticket"] == approved
    assert other.get(path).status_code == 404
    with Session(engine) as db:
        cases = published(db)
    assert len(cases) == int(share)
    if share:
        assert cases[0]["answer"] == edits["solution"]
        assert cases[0]["evidence"] == edits["evidence"]
        assert data["transcript"] not in str(cases)
        assert ticket["reporter"] not in str(cases)

    retract = {"revision": approved["revision"], "action": "withdraw"}
    assert owner.post(review, json=retract).status_code == 422
    retract["reason"] = "New observations require review"
    withdrawn = owner.post(review, json=retract).json()["ticket"]
    assert withdrawn["status"] == "withdrawn"
    assert withdrawn["reason"] == retract["reason"]
    assert [event["action"] for event in withdrawn["history"]] == ["open", "draft", "approve", "withdraw"]
    with Session(engine) as db:
        assert published(db) == []
