"""Engineer-only archive and the separate, reviewed projection for members."""

from uuid import uuid4

from sqlalchemy import JSON, CheckConstraint, LargeBinary, Text, case, column, func, literal, or_, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base

_LIST_FIELDS = (
    "id", "status", "revision", "created_at", "updated_at", "filename", "format", "size",
    "original_available", "pages", "chars", "truncated", "notice", "instrument", "kind",
    "model", "title", "conditions", "summary",
)
_EVENT_FIELDS = ("at", "actor", "action", "reason", "revision")
_HIGHLIGHT_FIELDS = ("question", "answer", "page")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        CheckConstraint("original_available OR length(original) = 0", name="documents_no_unavailable_bytes"),
    )

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    revision: Mapped[int] = mapped_column()
    __mapper_args__ = {"version_id_col": revision}

    status: Mapped[str] = mapped_column(index=True)
    created_at: Mapped[str]
    updated_at: Mapped[str] = mapped_column(index=True)
    digest: Mapped[str] = mapped_column(unique=True)
    original_available: Mapped[bool] = mapped_column(default=True)
    filename: Mapped[str]
    format: Mapped[str]
    size: Mapped[int]
    pages: Mapped[int | None]
    chars: Mapped[int]
    truncated: Mapped[bool]
    notice: Mapped[str]
    instrument: Mapped[str]
    kind: Mapped[str]
    model: Mapped[str]
    title: Mapped[str]
    conditions: Mapped[str]
    summary: Mapped[str]
    highlights: Mapped[list[dict]] = mapped_column(JSON)
    history: Mapped[list[dict]] = mapped_column(JSON)
    # Keep large values last so SQLite can fetch metadata without traversing a file.
    text: Mapped[str] = mapped_column(Text, deferred=True)
    original: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)

    def view(self, detail=False, snippet="") -> dict:
        item = {key: getattr(self, key) for key in _LIST_FIELDS}
        item["snippet"] = snippet
        if detail:
            item["digest"] = self.digest
            item["history"] = [{k: event[k] for k in _EVENT_FIELDS} for event in self.history]
            item["highlights"] = [{k: h.get(k, "") for k in _HIGHLIGHT_FIELDS} for h in self.highlights]
        return item


def document_counts(db: Session) -> dict:
    counts = {"draft": 0, "published": 0, "withdrawn": 0}
    counts.update(db.execute(select(Document.status, func.count()).group_by(Document.status)).all())
    counts["total"] = sum(counts.values())
    return counts


def _match(db, q):
    """Literal matches, including Chinese text stored as JSON escapes."""
    pg = db.get_bind().dialect.name == "postgresql"
    index = func.strpos if pg else func.instr

    def position(value):
        return index(func.lower(value), func.lower(q))

    elements = func.json_array_elements if pg else func.json_each
    rows = elements(Document.highlights).table_valued(column("value", JSON))
    highlight = (
        select(1).select_from(rows).where(or_(*(
            position(rows.c.value[k].as_string()) > 0 for k in _HIGHLIGHT_FIELDS
        ))).correlate(Document).exists()
    )
    pos = position(Document.text)
    metadata = (Document.filename, Document.title, Document.model, Document.conditions, Document.summary)
    matches = or_(*(position(field) > 0 for field in metadata), highlight, pos > 0)
    start = case((pos > 64, pos - 64), else_=1)
    snippet = case((pos > 0, func.substr(Document.text, start, 200)), else_="")
    return matches, snippet


def search_documents(db: Session, *, q="", instrument="", kind="", status="", offset=0, limit=20) -> dict:
    filters = [field == value for field, value in (
        (Document.instrument, instrument), (Document.kind, kind), (Document.status, status)
    ) if value]
    snippet = literal("")
    if q:
        matches, snippet = _match(db, q)
        filters.append(matches)
    counts = document_counts(db)
    total = db.scalar(select(func.count()).select_from(Document).where(*filters)) if filters else counts["total"]
    query = (
        select(*(getattr(Document, k) for k in _LIST_FIELDS), snippet.label("snippet"))
        .where(*filters).order_by(Document.updated_at.desc(), Document.id).offset(offset).limit(limit)
    )
    return {"documents": [dict(row) for row in db.execute(query).mappings()], "total": total, "counts": counts}


def document_sources(db: Session) -> list[dict]:
    """Fetch only approved fields. A later revision must not reuse an older citation."""
    query = (
        select(Document.id, Document.revision, Document.instrument, Document.kind, Document.model,
               Document.title, Document.conditions, Document.summary, Document.highlights)
        .where(Document.status == "published").order_by(Document.id)
    )
    sources = []
    for row in db.execute(query):
        base = {
            "kind": "document", "origin": row.kind, "instrument": row.instrument,
            "model": row.model, "conditions": row.conditions, "source_title": row.title,
            "source_url": "", "author_role": "", "role_url": "", "keywords": "",
            "role_basis": "实验室审核员整理的文件摘录，仅供查证。",
            "evidence": "", "outcome": "", "media_url": "", "media_kind": "", "media_status": "",
        }
        key = f"doc-{row.id}-{row.revision}"
        if row.summary.strip():
            sources.append({**base, "id": f"{key}-0", "title": row.title,
                            "question": "", "answer": row.summary, "page": ""})
        for i, item in enumerate(row.highlights, 1):
            question, answer = item.get("question", ""), item.get("answer", "")
            if question.strip() and answer.strip():
                sources.append({**base, "id": f"{key}-{i}", "title": question,
                                "question": question, "answer": answer, "page": item.get("page", "")})
    return sources
