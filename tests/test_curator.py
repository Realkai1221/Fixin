"""Reviewer decisions must affect the local library without exposing the review desk."""

import re
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session


ORIGIN = "http://127.0.0.1:8877"
DESK = "/api/curator"
PAPER = {
    "instrument": "scope", "origin": "paper", "title": "示例论文中的光标间距",
    "url": "https://example.org/markers",
}
DETAILS = {
    **PAPER, "provider": "示例期刊", "year": "2025", "model": "FictionalScope881",
    "question": "银杏光标间距为什么跳格？", "conditions": "仅适用于示例仪器的离线回放界面",
    "answer": "对照示例附图检查光标间距显示。", "evidence": "原文第二页图一说明跳格现象。",
}


def ok(response):
    assert response.status_code == 200, response.text
    return response.json()


def reload_sources(engine):
    from fixin.library import load_sources

    with Session(engine) as db:
        load_sources(db)


@pytest.fixture
def lab(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'curator.db'}"
    monkeypatch.setenv("FIXIN_DATABASE_URL", url)
    monkeypatch.setenv("FIXIN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    from fixin import auth
    from fixin.db import Base, get_db
    from fixin.main import app

    # No lifespan startup against an engine previously imported by another test.
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def enforce_foreign_keys(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")

    def test_db():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    Base.metadata.create_all(engine)
    reload_sources(engine)
    monkeypatch.setitem(app.dependency_overrides, get_db, test_db)
    clients = [
        TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN}, client=(f"127.0.0.{ip}", 50000))
        for ip in range(61, 65)
    ]
    admin, engineer, member, _ = clients
    password = str(uuid4())
    auth.recent_attempts.cache_clear()
    try:
        for client, name in ((admin, "Owner"), (member, "Reader"), (engineer, "Editor")):
            credentials = {"name": name, "password": password}
            user = ok(client.post("/api/register", json=credentials))["user"]
            if client is engineer:
                ok(admin.patch(f"/api/users/{user['id']}", json={"role": "engineer"}))
                ok(engineer.post("/api/login", json=credentials))
        yield *clients, engine
    finally:
        auth.recent_attempts.cache_clear()
        for client in clients:
            client.close()
        engine.dispose()


def test_portal_serves_current_ui_without_granting_data_access(lab, tmp_path):
    from fixin.main import UI_PATH, ui_prefix

    admin, engineer, member, guest, _ = lab
    for route in ("/", "/engineer", "/static/index.html"):
        shell = guest.get(route)
        assert shell.status_code == 200
        assert "no-store" in shell.headers["cache-control"]
        paths = re.findall(r'(?:src|href)="([^"]+)"', shell.text)
        assert f"{UI_PATH}/app.js" in paths and f"{UI_PATH}/app.css" in paths
        assert all(path.startswith(UI_PATH + "/") for path in paths)
    for path in [*paths, UI_PATH + "/curator.js", UI_PATH + "/document-upload.css"]:
        asset = guest.get(path)
        assert asset.status_code == 200 and "no-cache" in asset.headers["cache-control"]
    assert guest.get(DESK).status_code == 401
    assert member.get(DESK).status_code == 403
    assert admin.get(DESK).status_code == engineer.get(DESK).status_code == 200

    # Changing only a nested dependency must also invalidate the entry module.
    (tmp_path / "app.js").write_text("import './curator.js'")
    child = tmp_path / "curator.js"
    child.write_text("export const nav = 'old'")
    old = ui_prefix(tmp_path)
    child.write_text("export const nav = 'new'")
    assert ui_prefix(tmp_path) != old


def rows(client, path="/api/library"):
    records = ok(client.get(path))["records"]
    by_id = {r["id"]: r for r in records}
    assert len(by_id) == len(records)
    return by_id


def change(client, row, action, **values):
    return client.post(f"{DESK}/{row['id']}", json={
        "revision": row["revision"], "action": action, **values,
    })


def test_only_current_reviewers_can_access_desk_or_write(lab):
    admin, engineer, member, guest, _ = lab
    draft = ok(engineer.post(DESK, json=DETAILS))["record"]
    for client, status in [(guest, 401), (member, 403)]:
        assert client.get(DESK).status_code == status
        assert client.post(DESK, json=PAPER).status_code == status
        assert change(client, draft, "approve").status_code == status
    assert admin.post(DESK, json=PAPER, headers={"Origin": "https://example.org"}).status_code == 403
    editor = ok(engineer.get("/api/me"))["user"]
    ok(admin.patch(f"/api/users/{editor['id']}", json={"role": "user"}))
    assert change(engineer, draft, "approve").status_code == 401
    assert rows(admin, DESK)[draft["id"]] == draft
    assert draft["id"] not in rows(member)


def test_supplementary_lead_is_reviewed_versioned_and_revocable(lab):
    admin, engineer, member, guest, engine = lab
    draft = ok(engineer.post(DESK, json=PAPER))["record"]
    key = draft["id"]
    assert key.startswith("curated-") and draft["status"] == "draft"
    assert change(admin, draft, "approve").status_code == 422
    assert change(admin, draft, "approve", fields=DETAILS).status_code == 422
    ready = ok(change(engineer, draft, "edit", fields=DETAILS))["record"]
    assert change(admin, draft, "approve").status_code == 409
    assert key not in rows(admin) and key not in rows(member)

    published = ok(change(admin, ready, "approve", reason="审核备注甲"))["record"]
    assert published["status"] == "published"
    assert change(engineer, published, "edit", fields=PAPER).status_code == 409
    assert change(engineer, published, "retire", reason="测试").status_code == 409
    reload_sources(engine)
    assert rows(engineer, DESK)[key] == published
    lead = rows(member)[key]
    assert lead["kind"] == "curated" and lead["source_url"] == PAPER["url"]
    assert lead["answer"] == DETAILS["answer"] and lead["origin"] == "paper"
    assert lead["trust"]["tier"] == 2
    assert {"history", "revision", "status", "author", "actor", "reason"}.isdisjoint(lead)
    assert "审核备注甲" not in str(lead) and "Editor" not in str(lead)
    assert key not in rows(guest)
    assert ok(guest.get("/api/info"))["counts"].get("curated", 0) == 0
    assert ok(member.get("/api/info"))["counts"]["curated"] == 1

    question = {k: DETAILS[k] for k in ("model", "instrument", "question")}
    result = ok(member.post("/api/ask", json=question))
    assert result["kind"] == "refer" and key in {r["id"] for r in result["sources"]}
    assert "审核备注甲" not in str(result)
    assert key not in str(ok(guest.post("/api/ask", json=question)))

    assert change(engineer, published, "withdraw", reason="  ").status_code == 422
    withdrawn = ok(change(engineer, published, "withdraw", reason="修正引文"))["record"]
    assert withdrawn["status"] == "withdrawn"
    assert key not in rows(member) and key not in str(ok(member.post("/api/ask", json=question)))
    assert change(admin, withdrawn, "approve").status_code == 409
    revised = {**DETAILS, "answer": "请参阅修订后的图二说明。"}
    edited = ok(change(engineer, withdrawn, "edit", fields=revised))["record"]
    assert edited["status"] == "draft" and key not in rows(member)
    latest = ok(change(admin, edited, "approve"))["record"]
    assert rows(member)[key]["answer"] == revised["answer"]
    assert latest["revision"] == 6
    assert [e["action"] for e in latest["history"]] == [
        "create", "edit", "approve", "withdraw", "edit", "approve",
    ]
    assert [e["actor"] for e in latest["history"]] == [
        "Editor", "Editor", "Owner", "Editor", "Editor", "Owner",
    ]
    assert latest["history"][3]["reason"] == "修正引文"
    assert DETAILS["answer"] not in str(latest)


def test_seed_retirement_is_reversible_and_survives_reload(lab):
    admin, engineer, member, guest, engine = lab
    query = {"instrument": "awg", "model": "AWG5000", "question": "2 Vpp 实测 4 Vpp",
             "setup": "yes", "load": "high"}
    before = ok(guest.post("/api/ask", json=query))
    assert before["kind"] == "guide"
    key = before["sources"][0]["id"]
    original = rows(guest)[key]
    seed = rows(engineer, DESK)[key]
    assert seed["revision"] == 0 and seed["status"] == "active"
    assert change(engineer, seed, "edit", fields=DETAILS).status_code == 409
    assert change(engineer, seed, "retire").status_code == 422
    for reason in ("\u200b", "疑似凭据 API_KEY=placeholder"):
        rejected = change(engineer, seed, "retire", reason=reason)
        assert rejected.status_code == 422 and reason not in rejected.text

    # Two reviewers using the same original revision must produce just one decision.
    ok(change(engineer, seed, "retire", reason="待复核"))
    assert change(admin, seed, "retire", reason="重复请求").status_code == 409
    reload_sources(engine)
    retired = rows(admin, DESK)[key]
    assert retired["status"] == "retired" and retired["revision"] == 1
    for client in (guest, member):
        assert key not in rows(client)
        answer = ok(client.post("/api/ask", json=query))
        assert answer["kind"] == "refer" and key not in str(answer)
    assert change(admin, retired, "restore").status_code == 422
    restored = ok(change(admin, retired, "restore", reason="核对完成"))["record"]
    assert restored["status"] == "active" and restored["revision"] == 2
    assert [e["action"] for e in restored["history"]] == ["retire", "restore"]
    assert change(engineer, seed, "retire", reason="过期请求").status_code == 409
    assert rows(member)[key] == original
    assert ok(guest.post("/api/ask", json=query))["kind"] == "guide"


def test_ticket_summaries_do_not_copy_private_content_or_bypass_consent(lab):
    admin, engineer, member, guest, _ = lab
    for share in (False, True):
        ticket = ok(member.post("/api/tickets", json={
            "request_id": str(uuid4()), "instrument": "scope", "model": "Demo100",
            "question": "读取失败", "transcript": "私有对话甲", "context": "私有条件乙", "share": share,
        }))["ticket"]
        key = ticket["id"]
        pending = ok(engineer.get(DESK))
        assert next(t for t in pending["tickets"] if t["id"] == key)["status"] == "open"
        assert "私有对话甲" not in str(pending) and "私有条件乙" not in str(pending)
        decision = {"action": "approve", "revision": ticket["revision"], "draft": {
            "scope": "演示回放模式", "solution": "核对记录格式", "evidence": "演示数据重复读取三次成功",
        }}
        ok(engineer.post(f"/api/tickets/{key}/review", json=decision))
        desk = ok(admin.get(DESK))
        summary = next(t for t in desk["tickets"] if t["id"] == key)
        assert summary["status"] == "approved" and summary["share"] is share
        assert summary["origin"] == "customer"
        assert set(summary) == {"id", "instrument", "model", "status", "title", "share", "updated_at", "origin"}
        assert "私有对话甲" not in str(desk) and "私有条件乙" not in str(desk)
        case = f"case-{key}"
        assert case not in {r["id"] for r in desk["records"]}
        assert (case in rows(member)) is share
        assert case not in rows(guest)
        assert admin.post(f"{DESK}/{case}", json={
            "action": "retire", "revision": 0, "reason": "须走工单流程",
        }).status_code == 404


def test_dashboard_counts_files_and_outcomes_without_copying_them(lab):
    admin, engineer, member, _, _ = lab
    desk = ok(engineer.get(DESK))
    assert desk["documents"]["total"] == desk["feedback"]["total"] == 0
    ok(admin.post("/api/documents", data={"instrument": "scope", "authorized": "true"},
                  files={"file": ("archive-only.txt", b"private archive notes", "text/plain")}))
    question = {"model": "Demo100", "instrument": "scope", "question": "离线记录读取失败"}
    for outcome in ("solved", "unresolved"):
        answer = ok(member.post("/api/ask", json=question))
        ok(member.post("/api/feedback", json={
            **question, "feedback_token": answer["feedback_token"],
            "request_id": str(uuid4()), "outcome": outcome, "attempts": "私有反馈记录",
        }))
    desk = ok(engineer.get(DESK))
    assert desk["documents"] == {"total": 1, "published": 0, "draft": 1, "withdrawn": 0}
    assert desk["feedback"] == {"total": 2, "solved": 1}
    assert desk["tickets"] == []
    for private in ("archive-only.txt", "private archive notes", "私有反馈记录"):
        assert private not in str(desk)


def test_ticket_reference_lookup_obeys_role_instrument_and_current_publication(lab):
    admin, engineer, member, guest, _ = lab
    ticket = ok(member.post("/api/tickets", json={
        "request_id": str(uuid4()), "instrument": "scope", "model": DETAILS["model"],
        "question": DETAILS["question"], "transcript": "仅在工单内部查看的对话",
    }))["ticket"]
    path = f"/api/tickets/{ticket['id']}"
    lookup = path + "/references"
    search = {"query": "银杏 光标间距"}
    assert guest.post(lookup, json=search).status_code == 401
    assert member.post(lookup, json=search).status_code == 403
    assert engineer.post("/api/tickets/absent/references", json=search).status_code == 404

    # A same-instrument comparison is marked as a mismatch. Other instruments are excluded.
    alternatives = [
        {**DETAILS, "model": "Alternate554", "url": "https://example.org/alternate"},
        {**DETAILS, "instrument": "awg", "url": "https://example.org/unrelated"},
    ]
    published = []
    for fields in [DETAILS, *alternatives]:
        draft = ok(engineer.post(DESK, json=fields))["record"]
        assert ok(engineer.post(lookup, json={"source_id": draft["id"]}))["total"] == 0
        published.append(ok(change(admin, draft, "approve", reason="内部审核说明"))["record"])
    matching, other, unrelated = published
    results = ok(engineer.post(lookup, json=search))
    assert results["total"] == 2
    assert [(r["id"], r["model_match"]) for r in results["records"]] == [
        (matching["id"], True), (other["id"], False),
    ]
    assert "内部审核说明" not in str(results) and ticket["transcript"] not in str(results)
    assert ok(admin.post(lookup, json={"source_id": unrelated["id"]}))["total"] == 0
    exact = {"source_id": matching["id"]}
    assert ok(engineer.post(lookup, json=exact))["records"] == [results["records"][0]]
    ok(change(admin, matching, "withdraw", reason="补充依据"))
    assert ok(engineer.post(lookup, json=exact)) == {"total": 0, "records": []}
    assert ok(engineer.post(lookup, json=search))["total"] == 1
    ok(admin.post(path + "/review", json={
        "revision": ticket["revision"], "action": "approve",
        "draft": {"scope": DETAILS["conditions"], "solution": "核对显示设置", "evidence": "回放三次显示一致"},
    }))
    assert engineer.post(lookup, json=search).status_code == 409
