"""Local reference data is curated separately from confidential service tickets."""
import json
from collections import Counter
from pathlib import Path

from sqlalchemy import JSON, select
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, ROOT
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


def sources(db: Session, signed_in: bool):
    rows = published(db) if signed_in else []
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


def statistics(records):
    count = Counter(r["kind"] for r in records)
    count["students"] = sum(r["kind"] == "question" and r["author_role"] == "student" for r in records)
    count["professional"] = sum(r["kind"] == "case" and r["author_role"] in ("engineer", "instructor") for r in records)
    docs = {r.get("document",r["instrument"]) for r in records if r["kind"] == "manual"}
    count["manuals"] = len(docs - {"hall"})
    count["guides"] = len(docs & {"hall"})
    count["images"] = sum(bool(r.get("image")) for r in records)
    count["illustrated"] = sum(bool(r.get("image")) or r.get("media_status") == "image" for r in records)
    return dict(count)
