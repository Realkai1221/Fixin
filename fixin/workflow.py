"""Lab tickets, engineer decisions and the subset eligible for retrieval."""

from datetime import datetime, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, StrictBool
from sqlalchemy import JSON, ForeignKey, UniqueConstraint, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.orm.exc import StaleDataError

from .auth import User, current_user, engineer_required
from .db import Base, get_db

router = APIRouter(prefix="/api")


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request_id: UUID
    instrument: Literal["scope", "awg", "dmm", "hall", "michelson"]
    model: str = Field(default="", max_length=200)
    question: str = Field(min_length=1, max_length=4000, pattern=r"\S")
    context: str = Field(default="", max_length=8000)
    transcript: str = Field(default="", max_length=60000)
    attempts: str = Field(default="", max_length=8000)
    solution: str = Field(default="", max_length=8000)
    evidence: str = Field(default="", max_length=8000)
    share: StrictBool = False


class Draft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(default="", max_length=240)
    question: str = Field(default="", max_length=4000)
    scope: str = Field(default="", max_length=8000)
    solution: str = Field(default="", max_length=8000)
    evidence: str = Field(default="", max_length=8000)
    attempts: str = Field(default="", max_length=8000)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    revision: int = Field(ge=1, strict=True)
    action: Literal["draft", "approve", "withdraw"]
    draft: Draft | None = None
    reason: str = Field(default="", max_length=2000)


class Note(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    revision: int = Field(ge=1, strict=True)
    message: str = Field(min_length=1, max_length=4000)


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (UniqueConstraint("reporter_id", "request_id"),)

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    reporter_id: Mapped[str] = mapped_column(ForeignKey(User.id))
    reporter: Mapped[str]
    request_id: Mapped[str]
    instrument: Mapped[str]
    model: Mapped[str]
    share: Mapped[bool]
    # Keep the original submission unchanged even if a reviewer edits the summary.
    original: Mapped[dict] = mapped_column(JSON)
    draft: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(default="open", index=True)
    reviewer: Mapped[str] = mapped_column(default="")
    reason: Mapped[str] = mapped_column(default="")
    created_at: Mapped[str]
    updated_at: Mapped[str] = mapped_column(index=True)
    history: Mapped[list[dict]] = mapped_column(JSON)
    revision: Mapped[int] = mapped_column()
    # SQLAlchemy adds the previously read revision to the UPDATE predicate.
    __mapper_args__ = {"version_id_col": revision}

    def view(self):
        return {
            **self.original,
            "id": self.id, "reporter": self.reporter, "request_id": self.request_id,
            "instrument": self.instrument, "model": self.model, "share": self.share,
            "status": self.status, "revision": self.revision, "draft": self.draft,
            "reviewer": self.reviewer, "reason": self.reason, "history": self.history,
            "created_at": self.created_at, "updated_at": self.updated_at,
        }


def _visible(user: User):
    stmt = select(Ticket)
    if user.role not in ("admin", "engineer"):
        stmt = stmt.where(Ticket.reporter_id == user.id)
    return stmt


def _get_ticket(db: Session, user: User, ticket_id: str) -> Ticket:
    ticket = db.scalar(_visible(user).where(Ticket.id == ticket_id))
    if ticket is None:
        raise HTTPException(404, "找不到该工单。")
    return ticket


@router.get("/tickets")
def list_tickets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(_visible(user).order_by(Ticket.updated_at.desc()))
    return {"tickets": [row.view() for row in rows]}


@router.get("/tickets/{ticket_id}")
def get_ticket(ticket_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return {"ticket": _get_ticket(db, user, ticket_id).view()}


@router.post("/tickets")
def submit_ticket(data: Submission, user: User = Depends(current_user), db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc).isoformat()
    original = data.model_dump(exclude={"request_id", "instrument", "model", "share"})
    draft = Draft(
        title=data.question[:80], question=data.question, scope=data.context,
        attempts=data.attempts, solution=data.solution, evidence=data.evidence,
    )
    request_id = str(data.request_id)
    ticket = Ticket(
        request_id=request_id, reporter_id=user.id, reporter=user.name,
        instrument=data.instrument, model=data.model, share=data.share,
        original=original, draft=draft.model_dump(), created_at=now, updated_at=now,
        history=[{"action": "open", "actor": user.name, "at": now}],
    )
    # Auto-fill only a private draft. Remote processing requires a separate opt-in.
    from .extraction import extract_draft
    ticket.draft = extract_draft(ticket.draft, data.transcript, allow_external=False)["draft"]
    db.add(ticket)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        # An identical retry always returns the original ticket, even after review.
        ticket = db.scalar(select(Ticket).where(
            Ticket.reporter_id == user.id, Ticket.request_id == request_id
        ))
        if ticket is None:
            raise
        prior = ticket.view()
        if any(prior[key] != value for key, value in data.model_dump(mode="json").items()):
            raise HTTPException(409, "提交编号已用于不同的工单内容。") from None
    return {"ticket": ticket.view()}


@router.post("/tickets/{ticket_id}/notes")
def add_note(ticket_id: str, note: Note, user: User = Depends(current_user), db: Session = Depends(get_db)):
    ticket = _get_ticket(db,user,ticket_id)
    if ticket.revision != note.revision or ticket.status not in ("open", "draft"):
        raise HTTPException(409, "工单已更新或结案，请刷新后检查。")
    if sum(len(h.get("message","")) for h in ticket.history) + len(note.message) > 40000:
        raise HTTPException(422, "已达到工单补充记录的长度上限。")
    ticket.updated_at = datetime.now(timezone.utc).isoformat()
    ticket.history = [*ticket.history, {
        "action": "note", "actor": user.name, "at": ticket.updated_at, "message": note.message,
    }]
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(409, "工单已更新，请刷新后检查。") from None
    return {"ticket": ticket.view()}


@router.post("/tickets/{ticket_id}/review")
def review_ticket(
    ticket_id: str,
    decision: Decision,
    user: User = Depends(engineer_required),
    db: Session = Depends(get_db),
):
    ticket = _get_ticket(db, user, ticket_id)
    conflict = "工单已更新，请刷新后重新检查。"
    if decision.revision != ticket.revision:
        raise HTTPException(409, conflict)

    if decision.action == "withdraw":
        if ticket.status != "approved":
            raise HTTPException(409, "只能撤回已审核的案例。")
        if not decision.reason:
            raise HTTPException(422, "请填写撤回原因。")
        ticket.reason = decision.reason
        ticket.status = "withdrawn"
    else:
        if ticket.status not in ("open", "draft"):
            raise HTTPException(409, "该工单已结案。")
        if decision.draft is not None:
            ticket.draft = {**ticket.draft, **decision.draft.model_dump(exclude_unset=True)}
        if decision.action == "approve":
            required = ("title", "question", "scope", "solution", "evidence")
            if any(not ticket.draft.get(key) for key in required):
                raise HTTPException(422, "请补齐标题、问题、适用范围、解决方法和复测证据。")
            ticket.status = "approved"
        else:
            ticket.status = "draft"
        ticket.reviewer = user.name

    ticket.updated_at = datetime.now(timezone.utc).isoformat()
    ticket.history = [*ticket.history, {
        "action": decision.action, "actor": user.name, "at": ticket.updated_at,
    }]
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(409, conflict) from None
    return {"ticket": ticket.view()}


def published(db: Session) -> list[dict]:
    """Expose reviewed fields only, with consent checked on every retrieval."""
    rows = db.execute(
        select(Ticket.id, Ticket.instrument, Ticket.model, Ticket.draft)
        .where(Ticket.share.is_(True), Ticket.status == "approved")
        .order_by(Ticket.updated_at.desc())
    )
    return [
        {
            "id": "case-" + row.id, "kind": "approved", "instrument": row.instrument,
            "model": row.model, "title": row.draft["title"], "question": row.draft["question"],
            "conditions": row.draft["scope"], "answer": row.draft["solution"],
            "evidence": row.draft["evidence"], "keywords": row.draft["attempts"],
            "source_title": "Fixin · 实验室审核", "source_url": "", "page": "",
            "author_role": "engineer", "role_basis": "实验室审核账号确认，提交人同意共享",
            "media_url": "", "media_kind": "",
        }
        for row in rows
    ]
