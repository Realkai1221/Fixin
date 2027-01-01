"""Reviewer-managed references. Only published leads join a member's local search."""

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import JSON, ForeignKey, case, select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.orm.exc import StaleDataError

from .auth import Database, User, engineer_required
from .curator_fields import CuratedFields, contains_hidden_text, contains_sensitive_text
from .db import Base
from .document_store import document_counts
from .feedback import Feedback, feedback_counts
from .library import installed_sources
from .trust import decorate
from .workflow import Ticket

router = APIRouter(prefix="/api/curator")
Reviewer = Annotated[User, Depends(engineer_required)]
_CONFLICT = "资料已更新或状态已改变，请刷新核对。"


class Curation(Base):
    """Avoid mutating Source, which is resynchronized from disk at startup."""

    __tablename__ = "curations"
    # Seed overrides use the existing reference ID. New lead IDs have a separate prefix.
    id: Mapped[str] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(index=True)
    fields: Mapped[dict | None] = mapped_column(JSON(none_as_null=True))
    revision: Mapped[int] = mapped_column()
    __mapper_args__ = {"version_id_col": revision}


class CurationEvent(Base):
    """One audit event per committed revision, without storing old draft text."""

    __tablename__ = "curation_events"
    reference: Mapped[str] = mapped_column(ForeignKey(Curation.id), primary_key=True)
    revision: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    actor_id: Mapped[str] = mapped_column(ForeignKey(User.id))
    at: Mapped[str]
    action: Mapped[str]
    reason: Mapped[str]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, hide_input_in_errors=True)
    action: Literal["edit", "approve", "withdraw", "retire", "restore"]
    revision: int = Field(ge=0, le=2**31 - 1, strict=True)
    reason: str = Field(default="", max_length=500)
    fields: CuratedFields | None = None


def _lead(key, fields):
    """Project vetted fields only. No reviewer identities, audit notes or ticket content."""
    return {
        **{k: fields[k] for k in CuratedFields.model_fields}, "id": key, "kind": "curated",
        "source_url": fields["url"],
        "source_title": " · ".join(filter(None, (fields["provider"], fields["year"]))) or fields["title"],
        "role_basis": "实验室审核员整理的补充资料，仅供查证。", "author_role": "",
        "outcome": "", "role_url": "", "media_url": "", "media_kind": "", "media_status": "",
    }


def apply_curation(db: Session, rows: list[dict], signed_in: bool) -> list[dict]:
    """Apply reversible seed suppression and read the current publications on every query."""
    retired = set(db.scalars(select(Curation.id).where(Curation.status == "retired")))
    visible = [row for row in rows if row["id"] not in retired]
    if signed_in:
        query = select(Curation.id, Curation.fields).where(Curation.status == "published")
        visible.extend(_lead(key, fields) for key, fields in db.execute(query.order_by(Curation.id)))
    return visible


def _history(db, key=None):
    query = (
        select(CurationEvent.reference, CurationEvent.revision, CurationEvent.at,
               User.name.label("actor"), CurationEvent.action, CurationEvent.reason)
        .join(User, CurationEvent.actor_id == User.id)
        .order_by(CurationEvent.reference, CurationEvent.revision)
    )
    if key is not None:
        query = query.where(CurationEvent.reference == key)
    events = {}
    for row in db.execute(query).mappings():
        event = dict(row)
        events.setdefault(event.pop("reference"), []).append(event)
    return events


def _item(data, state, events):
    if data is None:
        data = _lead(state.id, state.fields)
    return {
        **decorate(dict(data)), "status": state.status if state else "active",
        "revision": state.revision if state else 0, "history": events.get(data["id"], []),
    }


@router.get("")
def desk(user: Reviewer, db: Database):
    events = _history(db)
    overrides = {}
    records = []
    for state in db.scalars(select(Curation).order_by(Curation.id)):
        if state.fields is None:
            overrides[state.id] = state
        else:
            records.append(_item(None, state, events))
    for data in installed_sources(db):
        records.append(_item(data, overrides.get(data["id"]), events))
    # Keep private messages, screenshots and retest evidence in the ticket workspace.
    origin = case(
        (Ticket.original["engineer_entry"].as_boolean().is_(True), "engineer"),
        (Feedback.outcome == "solved", "self"),
        (Feedback.id.is_not(None), "feedback"),
        else_="customer",
    )
    tickets = db.execute(
        select(Ticket.id, Ticket.draft["title"].as_string().label("title"), Ticket.instrument,
               Ticket.model, Ticket.status, Ticket.share, Ticket.updated_at, origin.label("origin"))
        .outerjoin(Feedback, Feedback.ticket_id == Ticket.id)
        .order_by(Ticket.updated_at.desc())
    ).mappings()
    return {
        "records": records, "tickets": [dict(row) for row in tickets],
        "documents": document_counts(db), "feedback": feedback_counts(db),
    }


def _save(db, user, source, state, action, reason=""):
    try:
        db.add(state)
        db.flush()
        db.add(CurationEvent(
            reference=state.id, revision=state.revision, actor_id=user.id,
            at=datetime.now(timezone.utc).isoformat(), action=action, reason=reason,
        ))
        db.flush()
        item = _item(source, state, _history(db, state.id))
        db.commit()
    except (StaleDataError, IntegrityError):
        # Includes concurrent first-time retirement attempts, both expecting revision zero.
        db.rollback()
        raise HTTPException(409, _CONFLICT) from None
    except DBAPIError:
        # Database exceptions can include confidential draft text and audit fields.
        db.rollback()
        raise HTTPException(503, "资料暂时无法写入，请稍后重试。") from None
    return {"record": item}


@router.post("")
def create_draft(fields: CuratedFields, user: Reviewer, db: Database):
    state = Curation(id="curated-" + str(uuid4()), status="draft", fields=fields.model_dump())
    return _save(db, user, None, state, "create")


@router.post("/{key}")
def change(key: str, data: Change, user: Reviewer, db: Database):
    if len(key) > 80 or not key.isprintable():
        raise HTTPException(404, "资料不存在。")
    state = db.get(Curation, key)
    source = None
    if state is None or state.fields is None:
        # Use exactly the same citation and installed asset projection as the desk.
        source = next((row for row in installed_sources(db) if row["id"] == key), None)
        if source is None:
            raise HTTPException(404, "资料不存在。")
    if (state.revision if state else 0) != data.revision:
        raise HTTPException(409, _CONFLICT)
    action = data.action
    if action in {"withdraw", "retire", "restore"} and not data.reason:
        raise HTTPException(422, "请填写变更原因。")
    check = data.reason.replace("\n", "").replace("\r", "").replace("\t", "")
    if contains_hidden_text(check) or contains_sensitive_text(data.reason):
        raise HTTPException(422, "请移除变更原因中的隐藏字符、联系方式或凭据。")
    if (action == "edit") != (data.fields is not None):
        raise HTTPException(422, "请单独保存草稿，再对已保存的版本进行审核。")

    if source is not None:
        current = state.status if state else "active"
        if (current, action) not in {("active", "retire"), ("retired", "restore")}:
            raise HTTPException(409, _CONFLICT)
        state = state or Curation(id=key, fields=None)
        state.status = "retired" if action == "retire" else "active"
    elif action == "edit" and state.status in {"draft", "withdrawn"}:
        fields = data.fields.model_dump()
        if state.status == "draft" and fields == state.fields:
            raise HTTPException(422, "资料尚未修改。")
        state.fields, state.status = fields, "draft"
    elif action == "approve" and state.status == "draft":
        try:
            CuratedFields.model_validate(state.fields).ensure_publishable()
        except ValidationError:
            raise HTTPException(422, "请按当前格式重新检查并保存草稿。") from None
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        state.status = "published"
    elif action == "withdraw" and state.status == "published":
        state.status = "withdrawn"
    else:
        raise HTTPException(409, _CONFLICT)
    return _save(db, user, source, state, action, data.reason)
