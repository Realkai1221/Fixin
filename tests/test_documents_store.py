"""Database boundary tests for the private archive and reviewed member records."""

from hashlib import sha256
from uuid import UUID

import pytest
from sqlalchemy import create_engine, event, inspect
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sqlalchemy.orm.exc import StaleDataError


@pytest.fixture
def archive(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'documents.sqlite3'}"
    monkeypatch.setenv("FIXIN_DATABASE_URL", url)
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    from fixin import document_store

    engine = create_engine(url)
    document_store.Document.__table__.create(engine)
    try:
        with Session(engine, expire_on_commit=False) as db:
            yield document_store, db
    finally:
        engine.dispose()


def save(archive, n=1, **fields):
    store, db = archive
    body = fields.pop("text", f"私有正文 {n}")
    raw = fields.pop("raw", body.encode())
    now = f"2026-01-{n:02d}T10:00:00+00:00"
    values = {
        "filename": f"附件{n}.txt", "format": "txt", "size": len(raw), "pages": None,
        "digest": sha256(raw).hexdigest(), "original": raw, "text": body, "chars": len(body),
        "truncated": False, "notice": "", "instrument": "scope", "kind": "manual",
        "model": "OscX800", "title": "光标显示", "conditions": "离线回放", "summary": "屏幕颜色",
        "highlights": [{"question": "蓝线在哪？", "answer": "右下角", "page": "图七"}],
        "status": "draft", "created_at": now, "updated_at": now,
        "history": [{"at": now, "actor": "工程师甲", "actor_id": "internal", "action": "upload",
                     "reason": "仅供审核", "revision": 1}],
    }
    item = store.Document(**{**values, **fields})
    db.add(item)
    db.commit()
    return item


def test_private_detail_and_deferred_payloads(archive):
    store, db = archive
    doc = save(archive)
    assert str(UUID(doc.id)) == doc.id and doc.revision == 1
    db.expunge_all()
    loaded = db.get(store.Document, doc.id)
    listing = store.search_documents(db)["documents"][0]
    assert listing == loaded.view() and listing["original_available"] is True
    assert not ({"digest", "history", "original", "text", "highlights"} & listing.keys())
    detail = loaded.view(detail=True)
    assert detail["digest"] == doc.digest
    assert set(detail["history"][0]) == {"at", "actor", "action", "reason", "revision"}
    assert detail["highlights"] == doc.highlights
    assert {"text", "original"} <= inspect(loaded).unloaded
    assert not {"text", "original"} & detail.keys()

    pdf = save(archive, 2, format="pdf", original=b"", original_available=False)
    assert pdf.view(detail=True)["original_available"] is False
    assert store.search_documents(db)["documents"][0]["original_available"] is False
    with pytest.raises(IntegrityError):
        save(archive, 3, format="pdf", original_available=False)


def test_digest_uniqueness_and_concurrent_review(archive):
    store, db = archive
    key = save(archive).id
    with pytest.raises(IntegrityError):
        save(archive, filename="改名.txt")
    db.rollback()
    with Session(db.get_bind()) as second:
        stale = second.get(store.Document, key)
        first = db.get(store.Document, key)
        first.status = "published"
        db.commit()
        assert first.revision == 2
        stale.title = "过期修订"
        with pytest.raises(StaleDataError):
            second.commit()
    assert store.document_counts(db) == {"draft": 0, "published": 1, "withdrawn": 0, "total": 1}


def test_literal_search_decodes_json_and_bounds_snippets(archive):
    store, db = archive
    text = "起始" + "甲" * 1000 + "Mixed_%标记" + "乙" * 220 + "尾部"
    doc = save(archive, text=text, highlights=[{"question": "蓝线在哪？", "answer": '右下角 "AbC"', "page": "图七"}])
    save(archive, 2, text="MixedAB标记", kind="paper", highlights=[])
    for q in ("附件1", "光标", "oscx800", "离线", "颜色", "蓝线", '角 "abc"', "图七"):
        result = store.search_documents(db, q=q, kind="manual")
        assert result["documents"] == [doc.view()]
    for q in ("question", "工程师甲", "仅供审核", doc.digest, "不存在", "' OR 1=1 --"):
        assert store.search_documents(db, q=q)["total"] == 0
    for q in ("起始", "mixed_%标记", "尾部"):
        result = store.search_documents(db, q=q)
        assert result["total"] == 1
        snippet = result["documents"][0]["snippet"]
        assert q in snippet.lower() and len(snippet) <= 200 and snippet in text


def test_filtered_pagination_and_query_count(archive):
    store, db = archive
    assert store.document_counts(db) == {"draft": 0, "published": 0, "withdrawn": 0, "total": 0}
    docs = [save(archive, n) for n in range(1, 7)]
    save(archive, 7, status="withdrawn")
    save(archive, 8, status="published")
    save(archive, 9, kind="paper")
    save(archive, 10, instrument="dmm")
    db.expunge_all()
    statements = []

    @event.listens_for(db.get_bind(), "before_cursor_execute")
    def record(conn, cursor, statement, params, context, multiple):
        statements.append(statement)

    filters = dict(instrument="scope", status="draft", kind="manual", limit=3)
    page = store.search_documents(db, **filters, offset=2)
    assert [row["id"] for row in page["documents"]] == [docs[i].id for i in (3, 2, 1)]
    assert page["total"] == 6
    assert page["counts"] == {"draft": 8, "published": 1, "withdrawn": 1, "total": 10}
    assert len(statements) <= 3
    assert not any(field in sql for sql in statements for field in (
        "documents.original,", "documents.text", "documents.history", "documents.highlights",
    ))
    empty = store.search_documents(db, **filters, offset=20)
    assert not empty["documents"] and empty["total"] == 6


def test_member_projection_is_revision_specific_and_omits_private_data(archive):
    store, db = archive
    save(archive, summary="未发布")
    save(archive, 2, status="withdrawn", summary="已撤回")
    doc = save(archive, 3, status="published", kind="paper", notice="不共享", highlights=[
        {"question": f"问题{i}", "answer": f"答复{i}", "page": "第九节", "internal": "隐藏"}
        for i in range(12)
    ])
    rows = store.document_sources(db)
    ids = {row["id"] for row in rows}
    assert len(ids) == len(rows) == 13 and rows == store.document_sources(db)
    assert all(row["kind"] == "document" and row["origin"] == "paper" for row in rows)
    assert rows[0]["answer"] == doc.summary and rows[-1]["page"] == "第九节"
    for secret in ("未发布", "已撤回", "不共享", "隐藏", "私有正文", "工程师甲", "仅供审核", doc.filename, doc.digest):
        assert secret not in str(rows)
    doc.status = "withdrawn"
    db.commit()
    assert store.document_sources(db) == []
    doc.status, doc.summary = "published", ""
    db.commit()
    newer = store.document_sources(db)
    assert len(newer) == 12 and ids.isdisjoint(row["id"] for row in newer)
