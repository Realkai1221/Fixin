"""Local reference data is curated separately from confidential service tickets."""
import json
import unicodedata
from collections import Counter
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import JSON, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, ROOT
from .instruments import matches_model
from .trust import decorate
from .workflow import published

DATA = ROOT / "data"
DOCUMENTS = {k: k for k in ("scope", "awg", "dmm", "hall", "michelson")}
DOCUMENTS["awg5000"] = "awg"


class Source(Base):
    __tablename__ = "sources"
    id: Mapped[str] = mapped_column(primary_key=True)
    data: Mapped[dict] = mapped_column(JSON)


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def has_manual(key: str) -> bool:
    return key in DOCUMENTS and (DATA / "manuals" / f"{key}.pdf").is_file()


def load_sources(db: Session):
    """Synchronize only the supplied references, leaving the lab's case history intact."""
    rows = load_json(DATA / "library.json")
    if not rows or len(set(r["id"] for r in rows)) != len(rows):
        raise ValueError("Missing or duplicate source IDs")
    existing = {row.id: row for row in db.scalars(select(Source))}
    for data in rows:
        row = existing.pop(data["id"], None)
        if row is None:
            db.add(Source(id=data["id"], data=data))
        elif row.data != data:
            row.data = data
    for stale in existing.values():
        db.delete(stale)
    db.commit()


def installed_sources(db: Session) -> list[dict]:
    rows = []
    # Local assets are optional. Keep citation metadata even without the files.
    installed = {key for key in DOCUMENTS if has_manual(key)}
    for record in db.scalars(select(Source.data)):
        if record["kind"] == "manual":
            record["local_pdf"] = record.get("document", record["instrument"]) in installed
        if record.get("image"):
            name = Path(record["image"]).name
            if record["image"] != f"/evidence/{name}" or not (DATA / "evidence" / name).is_file():
                record.pop("image")
        rows.append(record)
    return rows


def sources(db: Session, signed_in: bool):
    from .curator import apply_curation
    from .document_store import document_sources

    rows = published(db) if signed_in else []
    rows.extend(installed_sources(db))
    rows = apply_curation(db, rows, signed_in)
    if signed_in:
        rows.extend(document_sources(db))
    return rows


class TicketSearch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    query: str = Field(default="", max_length=100)
    offset: int = Field(default=0, ge=0, le=1_000_000, strict=True)
    source_id: str = Field(default="", max_length=160)


def ticket_references(db, ticket, search: TicketSearch):
    """Look up current, visible references. Never send the customer's question to a provider."""
    def normalize(text):
        return unicodedata.normalize("NFKC", text).casefold()

    terms = normalize(search.query).split()
    keys = ("model", "title", "question", "keywords", "conditions", "answer", "source_title", "page")
    rows = []
    for row in sources(db, signed_in=True):
        if ticket.instrument != row["instrument"] or (search.source_id and row["id"] != search.source_id):
            continue
        if terms:
            text = normalize(" ".join(str(row.get(k) or "") for k in keys))
            if not all(term in text for term in terms):
                continue
        matches = matches_model(ticket.instrument, ticket.model, row.get("model"))
        if ticket.instrument == "custom" and not matches:
            continue
        rows.append({**row, "model_match": matches})
    rows.sort(key=lambda r: (not r["model_match"], r["kind"] not in {"approved", "document", "curated"}))
    page = rows[search.offset:search.offset + 5]
    return {"total": len(rows), "records": [decorate(row) for row in page]}


def statistics(records):
    count = Counter(dict.fromkeys(("manual", "question", "reference", "simulation", "case"), 0))
    count.update(r["kind"] for r in records)
    count["students"] = sum(r["kind"] == "question" and r["author_role"] == "student" for r in records)
    count["professional"] = sum(r["kind"] == "case" and r["author_role"] in ("engineer", "instructor") for r in records)
    docs = {r.get("document",r["instrument"]) for r in records if r["kind"] == "manual"}
    count["manuals"] = len(docs - {"hall"})
    count["guides"] = len(docs & {"hall"})
    count["images"] = sum(bool(r.get("image")) for r in records)
    count["illustrated"] = sum(bool(r.get("image")) or r.get("media_status") == "image" for r in records)
    return dict(count)
