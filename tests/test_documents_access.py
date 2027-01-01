"""Exercise the private file archive through the actual login and document APIs."""

from hashlib import sha256

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session


API = "/api/documents"
ORIGIN = "http://127.0.0.1:8877"
TEXT = "内部记录 PRIVATE-TRACE-731\n仅供工程师阅读"
FILE = ("内部附件.txt", TEXT.encode(), "text/plain")
META = {"instrument": "scope", "authorized": "true"}
QA = {"question": "蓝色标记为何消失？", "answer": "请核对标记显示选项。", "page": "第 2 节"}
FIELDS = {"instrument": "scope", "kind": "manual", "model": "ScopeLab 931",
          "title": "标记显示设置", "conditions": "仅适用于模拟界面",
          "summary": "本节介绍图形标记。", "highlights": [QA]}
APPROVE = {"action": "approve", "revision": 2, "authorized": True}


@pytest.fixture
def lab(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'archive.db'}"
    monkeypatch.setenv("FIXIN_DATABASE_URL", url)
    monkeypatch.setenv("FIXIN_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    from fixin.db import Base, get_db
    from fixin.main import app

    engine = create_engine(url)
    Base.metadata.create_all(engine)

    def database():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    monkeypatch.setitem(app.dependency_overrides, get_db, database)
    clients = [TestClient(app, base_url=ORIGIN, headers={"Origin": ORIGIN},
                          client=(f"127.0.0.{i}", 50000)) for i in range(91, 95)]
    owner, engineer, member, guest = clients

    def register(client, name):
        credentials = {"name": name, "password": "archive-test-only"}
        user = client.post("/api/register", json=credentials).json()["user"]
        return user["id"], credentials

    try:
        register(owner, "Archivist")
        register(member, "Student")
        uid, credentials = register(engineer, "Reviewer")
        # A promotion invalidates old sessions, so the engineer signs in again.
        assert owner.patch("/api/users/" + uid, json={"role": "engineer"}).is_success
        assert engineer.post("/api/login", json=credentials).json()["user"]["role"] == "engineer"
        yield owner, engineer, member, guest, engine
    finally:
        for client in clients:
            client.close()
        engine.dispose()


def upload(client, **kwargs):
    return client.post(API, data=META, files={"file": FILE}, **kwargs)


def test_role_checks_and_same_origin_writes(lab):
    owner, engineer, member, guest, _ = lab
    doc = upload(owner).json()["document"]
    path = API + "/" + doc["id"]
    edit = {"revision": 1, "action": "edit", "fields": FIELDS}
    for client, expected in ((guest, 401), (member, 403)):
        for response in (client.get(API), client.get(path), client.get(path + "/preview"),
                         client.get(path + "/download"), upload(client),
                         client.post(API + "/search", json={}), client.post(path, json=edit)):
            assert response.status_code == expected
            assert doc["id"] not in response.text and "PRIVATE-TRACE" not in response.text

    for headers in ({"Origin": "https://other.invalid"}, {"Sec-Fetch-Site": "cross-site"}):
        assert upload(engineer, headers=headers).status_code == 403
        assert engineer.post(API + "/search", json={}, headers=headers).status_code == 403
        assert engineer.post(path, json=edit, headers=headers).status_code == 403
    assert engineer.get(path).json()["document"] == doc


def test_role_revoked_during_extraction_prevents_storage(lab, monkeypatch):
    from fixin import documents

    owner, engineer, *_ = lab
    uid = engineer.get("/api/me").json()["user"]["id"]
    extract = documents.extract_document

    def revoke_while_parsing(filename, raw):
        parsed = extract(filename, raw)
        assert owner.patch("/api/users/" + uid, json={"role": "user"}).is_success
        return parsed

    monkeypatch.setattr(documents, "extract_document", revoke_while_parsing)
    assert upload(engineer).status_code == 401
    assert engineer.get(API).status_code == 401
    assert owner.get(API).json()["total"] == 0


def test_private_file_round_trip_and_duplicate(lab):
    owner, engineer, *_ = lab
    response = upload(engineer)
    assert response.status_code == 200, response.text
    doc = response.json()["document"]
    assert (doc["status"], doc["revision"], doc["format"]) == ("draft", 1, "txt")
    assert doc["original_available"] is True
    assert doc["digest"] == sha256(FILE[1]).hexdigest()
    assert doc["size"] == len(FILE[1]) and doc["chars"] == len(TEXT)
    assert "PRIVATE-TRACE" not in response.text and "actor_id" not in response.text
    path = API + "/" + doc["id"]
    assert owner.get(path).json()["document"] == doc
    preview = owner.get(path + "/preview")
    assert preview.json()["text"] == TEXT
    original = owner.get(path + "/download")
    assert original.content == FILE[1]
    assert original.headers["content-type"] == "application/octet-stream"
    assert original.headers["content-disposition"].startswith("attachment")
    assert "sandbox" in original.headers["content-security-policy"]
    for result in (response, preview, original):
        assert "no-store" in result.headers["cache-control"]
        assert result.headers["x-content-type-options"] == "nosniff"

    duplicate = owner.post(API, data=META, files={"file": ("renamed.md", FILE[1])})
    assert duplicate.status_code == 409 and duplicate.json()["id"] == doc["id"]
    listing = engineer.get(API).json()
    assert listing["total"] == 1
    assert "PRIVATE-TRACE" not in str(listing)
    matches = owner.post(API + "/search", json={"q": "PRIVATE-TRACE"}).json()
    assert matches["total"] == 1 and "PRIVATE-TRACE" in matches["documents"][0]["snippet"]


def test_index_only_pdf_never_stores_or_serves_original(lab):
    from test_document_extract import pdf
    from fixin import documents

    owner, engineer, _, _, engine = lab
    response = engineer.post(API, data=META, files={"file": ("notes.pdf", pdf(attachment=True))})
    doc = response.json()["document"]
    path = API + "/" + doc["id"]
    assert doc["original_available"] is False
    assert owner.get(API).json()["documents"][0]["original_available"] is False
    preview = owner.get(path + "/preview").json()["text"]
    assert "Scope 2 Vpp" in preview and "private-sentinel" not in preview
    assert owner.post(API + "/search", json={"q": "private-sentinel"}).json()["total"] == 0
    assert owner.get(path + "/download").status_code == 404
    with Session(engine) as session:
        assert session.get(documents.Document, doc["id"]).original == b""


def published(client):
    library = client.get("/api/library").json()["records"]
    question = {"instrument": "scope", "model": FIELDS["model"], "question": QA["question"]}
    answer = client.post("/api/ask", json=question).json()
    assert answer["kind"] == "refer"
    for private in ("PRIVATE-TRACE", FILE[0], "Reviewer", "Archivist", "actor_id", "digest"):
        assert private not in str(library) and private not in str(answer)
    return ([row for row in library if row["kind"] == "document"],
            [row for row in answer["sources"] if row["kind"] == "document"])


def test_two_reviewers_publish_only_redacted_fields_and_can_withdraw(lab):
    owner, engineer, member, guest, _ = lab
    path = API + "/" + upload(engineer).json()["document"]["id"]
    assert owner.post(path, json={**APPROVE, "revision": 1}).status_code == 422
    edit = {"revision": 1, "action": "edit", "fields": FIELDS}
    assert engineer.post(path, json=edit).json()["document"]["revision"] == 2
    assert owner.post(path, json=edit).status_code == 409
    assert owner.post(path, json={**APPROVE, "authorized": False}).status_code == 422
    assert member.post(path, json=APPROVE).status_code == 403
    assert published(member) == ([], [])
    approved = owner.post(path, json=APPROVE).json()["document"]
    assert (approved["status"], approved["revision"]) == ("published", 3)
    assert engineer.post(path, json={**edit, "revision": 3}).status_code == 409
    assert member.get(path + "/download").status_code == 403
    assert published(guest) == ([], [])
    rows, sources = published(member)
    assert {row["answer"] for row in rows} == {FIELDS["summary"], QA["answer"]}
    assert any(row["answer"] == QA["answer"] for row in sources)

    retract = {"action": "withdraw", "revision": 3}
    assert engineer.post(path, json=retract).status_code == 422
    retract["reason"] = "需要核对版本"
    assert member.post(path, json=retract).status_code == 403
    withdrawn = engineer.post(path, json=retract).json()["document"]
    assert withdrawn["status"] == "withdrawn" and withdrawn["revision"] == 4
    assert [(e["action"], e["actor"]) for e in withdrawn["history"]] == [
        ("upload", "Reviewer"), ("edit", "Reviewer"), ("approve", "Archivist"),
        ("withdraw", "Reviewer")]
    assert withdrawn["history"][-1]["reason"] == retract["reason"]
    assert published(member) == ([], [])
    assert owner.post(path, json={**APPROVE, "revision": 4}).status_code == 409
    assert owner.post(path, json={**edit, "revision": 4}).json()["document"]["status"] == "draft"
    assert engineer.post(path, json={**APPROVE, "revision": 5}).is_success
    assert len(published(member)[0]) == 2


def test_upload_consent_file_count_and_size(lab):
    owner, *_ = lab
    for data in ({"instrument": "scope"}, {**META, "authorized": "false"}):
        assert owner.post(API, data=data, files={"file": FILE}).status_code == 422
    pair = [("file", FILE), ("file", ("other.txt", b"different"))]
    assert owner.post(API, data=META, files=pair).status_code == 422
    oversized = ("large.txt", b"x" * (25 * 1024 * 1024 + 1))
    assert owner.post(API, data=META, files={"file": oversized}).status_code == 413
    assert owner.get(API).json()["total"] == 0


def test_simultaneous_duplicate_and_approval(lab, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from fixin import documents

    owner, engineer, *_ = lab
    before_commit = Barrier(2, timeout=8)
    record = documents._record

    def simultaneous(*args):
        before_commit.wait()
        return record(*args)

    monkeypatch.setattr(documents, "_record", simultaneous)

    def compete(operation):
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = sorted(pool.map(operation, (owner, engineer)), key=lambda r: r.status_code)
        assert [r.status_code for r in results] == [200, 409]
        return [r.json() for r in results]

    created, duplicate = compete(upload)
    key = created["document"]["id"]
    assert duplicate["id"] == key and owner.get(API).json()["total"] == 1
    path = API + "/" + key
    edit = {"action": "edit", "revision": 1, "fields": FIELDS}
    compete(lambda client: client.post(path, json=edit))
    # A no-op save must leave both the audit trail and version unchanged.
    assert owner.post(path, json={**edit, "revision": 2}).json()["document"]["revision"] == 2
    compete(lambda client: client.post(path, json={"action": "approve", "revision": 2, "authorized": True}))
    reviewed = owner.get(path).json()["document"]
    assert reviewed["revision"] == 3 and reviewed["status"] == "published"
    assert [e["revision"] for e in reviewed["history"]] == [1, 2, 3]
