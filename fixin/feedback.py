"""Private, self-reported outcomes. Only reviewed tickets can enter the library."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import ForeignKey, UniqueConstraint, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from .instruments import Instrument
from .auth import User, current_user, engineer_required
from .db import Base, get_db

router = APIRouter(prefix="/api")
Outcome = Literal["solved", "partial", "unresolved"]
# One local server process. Restarting invalidates unsubmitted receipts.
_KEY = secrets.token_bytes(32)
_TTL = 24 * 60 * 60


class OutcomeFields(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    instrument: Instrument
    model: str = Field(default="", max_length=200)
    question: str = Field(min_length=1, max_length=4000, pattern=r"\S")
    outcome: Outcome
    context: str = Field(default="", max_length=2000)
    attempts: str = Field(default="", max_length=2000)
    solution: str = Field(default="", max_length=2000)
    evidence: str = Field(default="", max_length=2000)
    share: StrictBool = False


class FeedbackInput(OutcomeFields):
    feedback_token: str = Field(min_length=1, max_length=4096)


class LibraryFeedback(OutcomeFields):
    source_id: str = Field(min_length=1, max_length=160)


class Feedback(Base):
    __tablename__ = "answer_feedback"
    __table_args__ = (UniqueConstraint("reporter_id", "request_id"),)

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    reporter_id: Mapped[str] = mapped_column(ForeignKey(User.id))
    request_id: Mapped[str]
    request_digest: Mapped[str]
    receipt_id: Mapped[str] = mapped_column(unique=True)
    created_at: Mapped[str] = mapped_column(index=True)
    instrument: Mapped[str]
    model: Mapped[str]
    question: Mapped[str]
    answer_kind: Mapped[str]
    source_id: Mapped[str]
    source_title: Mapped[str]
    outcome: Mapped[str] = mapped_column(index=True)
    context: Mapped[str]
    attempts: Mapped[str]
    solution: Mapped[str]
    evidence: Mapped[str]
    share: Mapped[bool]
    revoked_at: Mapped[str | None]
    ticket_id: Mapped[str | None] = mapped_column(ForeignKey("tickets.id"), unique=True)
    revision: Mapped[int] = mapped_column()
    # A concurrent withdrawal must not be overwritten when a draft is created.
    __mapper_args__ = {"version_id_col": revision}

    def summary(self):
        return {
            "outcome": self.outcome, "answer_kind": self.answer_kind,
            "source_id": self.source_id, "source_title": self.source_title,
        }

    def view(self):
        return {
            **self.summary(), "id": self.id, "created_at": self.created_at,
            "instrument": self.instrument, "model": self.model, "question": self.question,
            "context": self.context, "attempts": self.attempts,
            "solution": self.solution, "evidence": self.evidence,
            "share": self.share, "revoked_at": self.revoked_at, "ticket_id": self.ticket_id,
        }


def _signature(body, question):
    # Bind the visible diagnosis to the exact question without retaining it on /ask.
    message = json.dumps([body, question.instrument, question.model, question.question])
    return hmac.new(_KEY, message.encode(), hashlib.sha256).hexdigest()


def issue_token(question, answer: dict, user: User | None) -> str | None:
    """Authenticate provenance only. A receipt does not validate the reported result."""
    kind = answer["kind"]
    if kind not in ("guide", "comparison", "refer") or answer.get("safety_stop"):
        return None
    # A referral can list several leads without relying on any one of them.
    sources = answer.get("sources") if kind != "refer" else None
    source = sources[0] if sources else {}
    claims = {
        "expires": int(time.time()) + _TTL, "owner": user.id if user else None,
        "receipt_id": str(uuid4()), "answer_kind": kind,
        "source_id": source.get("id", "")[:128], "source_title": source.get("title", "")[:240],
    }
    body = base64.urlsafe_b64encode(json.dumps(claims, ensure_ascii=False).encode()).decode()
    return body + "." + _signature(body, question)


def _verify(data: FeedbackInput, user: User) -> dict:
    body, _, signature = data.feedback_token.partition(".")
    if not hmac.compare_digest(signature.encode(), _signature(body, data).encode()):
        raise HTTPException(422, "回答凭证无效，请重新提问再提交反馈。")
    claims = json.loads(base64.urlsafe_b64decode(body))
    if claims["expires"] <= time.time():
        raise HTTPException(422, "回答凭证已过期，请重新提问再提交反馈。")
    if claims["owner"] and claims["owner"] != user.id:
        raise HTTPException(403, "请使用提问时的账号提交反馈。")
    return {key: claims[key] for key in ("receipt_id", "answer_kind", "source_id", "source_title")}


@router.post("/feedback")
def submit_feedback(data: FeedbackInput, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return _save(data, user, db)


@router.post("/feedback/library")
def from_library(data: LibraryFeedback, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Report an outcome after reading an entry without starting an AI conversation."""
    return _save(data, user, db)


def _library_origin(data, db):
    from .library import sources

    row = next((r for r in sources(db, signed_in=True) if r["id"] == data.source_id), None)
    if not row or row["model"] != data.model or row["instrument"] != data.instrument:
        raise HTTPException(409, "资料已更新、撤回或与仪器不符，请刷新后核对。")
    # Direct attribution is the reader's own choice. It does not prove that
    # a diagnosis was issued or that the reader's result has been reproduced.
    return {"receipt_id": str(uuid4()), "answer_kind": "library",
            "source_id": row["id"], "source_title": row["title"][:240]}


def _save(data: FeedbackInput | LibraryFeedback, user: User, db: Session):
    fingerprint = hashlib.sha256(data.model_dump_json().encode()).hexdigest()
    existing = select(Feedback).where(
        Feedback.reporter_id == user.id, Feedback.request_id == str(data.request_id)
    )
    # Even a restart between committing the row and returning it must not lose
    # the response. No new content can be accepted without a valid receipt.
    prior = db.scalar(existing)
    if prior and prior.request_digest == fingerprint:
        return {"feedback": prior.view()}
    provenance = _verify(data, user) if isinstance(data, FeedbackInput) else _library_origin(data, db)
    values = data.model_dump(mode="json", exclude={"feedback_token", "source_id"})
    row = Feedback(
        **values, **provenance, reporter_id=user.id, request_digest=fingerprint,
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        row = db.scalar(existing)
        if row is None or row.request_digest != fingerprint:
            raise HTTPException(409, "此回答或提交编号已记录反馈，请前往我的工单查看。") from None
    return {"feedback": row.view()}


def _counts(db: Session) -> dict:
    counts = {"solved": 0, "partial": 0, "unresolved": 0}
    counts.update(db.execute(select(Feedback.outcome, func.count()).group_by(Feedback.outcome)).all())
    return counts


def feedback_counts(db: Session) -> dict:
    counts = _counts(db)
    return {"total": sum(counts.values()), "solved": counts["solved"]}


def _page(db, stmt, offset, limit):
    rows = db.scalars(stmt.order_by(Feedback.created_at.desc(), Feedback.id.desc()).offset(offset).limit(limit))
    return [row.view() for row in rows]


@router.get("/feedback")
def list_feedback(
    outcome: Outcome | None = None, offset: int = Query(default=0, ge=0, le=2**31-1),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(engineer_required), db: Session = Depends(get_db),
):
    counts = _counts(db)
    stmt = select(Feedback)
    if outcome:
        stmt = stmt.where(Feedback.outcome == outcome)
    total = counts[outcome] if outcome else sum(counts.values())
    return {"items": _page(db, stmt, offset, limit), "total": total, "counts": counts}


@router.get("/feedback/mine")
def my_feedback(
    offset: int = Query(default=0, ge=0, le=2**31-1), limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    stmt = select(Feedback).where(Feedback.reporter_id == user.id)
    total = db.scalar(stmt.with_only_columns(func.count(Feedback.id)))
    return {"items": _page(db, stmt, offset, limit), "total": total}
