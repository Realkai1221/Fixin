"""Engineers' private file archive. Publication covers reviewed fields only."""

from datetime import datetime, timezone
from hashlib import sha256
from threading import BoundedSemaphore
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm.exc import StaleDataError
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException as FormError

from .auth import Database, User, current_user, engineer_required, optional_user
from .document_extract import MAX_BYTES, extract_document
from .document_fields import Change, DocumentFields, Search, filename_safe
from .document_store import Document, search_documents

router = APIRouter(prefix="/api/documents")
Reviewer = Annotated[User, Depends(engineer_required)]
_CONFLICT = "文件状态或版本已变更，请刷新后重试。"
_FORM_ERROR = "请上传一个文件，并核对仪器类别及资料信息。"
_FORM_FIELDS = {"instrument", "kind", "model", "title", "conditions", "summary", "authorized"}
# Limit simultaneous large multipart buffers and parser jobs per server process.
_uploads = BoundedSemaphore(2)


def _get(db, key):
    try:
        record = db.get(Document, str(UUID(key))) if len(key) == 36 else None
    except ValueError:
        record = None
    if record is None:
        raise HTTPException(404, "找不到这份文件。")
    return record


def _duplicate(db, digest):
    key = db.scalar(select(Document.id).where(Document.digest == digest))
    if key:
        return JSONResponse({"id": key, "detail": "相同文件已归档，请在文件库中查找。"}, status_code=409)


def _record(db, user, doc, action, reason=""):
    """Version the audit entry and the file's publication state in one transaction."""
    now = datetime.now(timezone.utc).isoformat()
    if action == "upload":
        doc.created_at = now
    doc.updated_at = now
    doc.history = [*(doc.history or []), {
        "revision": (doc.revision or 0) + 1, "at": now, "actor": user.name,
        "actor_id": user.id, "action": action, "reason": reason,
    }]
    digest = doc.digest
    try:
        db.add(doc)
        db.flush()
        result = doc.view(detail=True)
        db.commit()
    except (StaleDataError, IntegrityError):
        db.rollback()
        if action == "upload" and (duplicate := _duplicate(db, digest)):
            return duplicate
        raise HTTPException(409, _CONFLICT) from None
    except DBAPIError:
        # Never include database parameters (including the original bytes) in an error.
        db.rollback()
        raise HTTPException(503, "资料暂时无法写入，请稍后重试。") from None
    return {"document": result}


@router.get("")
def listing(user: Reviewer, db: Database):
    return search_documents(db, **Search().model_dump())


@router.post("/search")
def search(body: Search, user: Reviewer, db: Database):
    # Private keywords belong in the request body, not access logs.
    return search_documents(db, **body.model_dump())


async def _read_form(request):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "multipart/form-data":
        raise HTTPException(422, _FORM_ERROR)
    try:
        async with request.form(max_files=1, max_fields=len(_FORM_FIELDS), max_part_size=16384) as form:
            values = dict(form)
            file = values.pop("file", None)
            if (len(form.multi_items()) != len(form) or not isinstance(file, UploadFile)
                    or not values.keys() <= _FORM_FIELDS or not all(isinstance(v, str) for v in values.values())):
                raise HTTPException(422, _FORM_ERROR)
            if values.pop("authorized", None) != "true":
                raise HTTPException(422, "请确认拥有在本实验室归档该文件的权限。")
            # Some multipart parsers silently remove a Windows directory before exposing the name.
            if "\\" in file.headers.get("content-disposition", ""):
                raise HTTPException(422, "请仅使用文件名，不要包含目录。")
            try:
                name = filename_safe(file.filename or "")
            except ValueError as exc:
                raise HTTPException(422, str(exc)) from None
            fields = DocumentFields.model_validate(values)
            data = await file.read(MAX_BYTES + 1)
    except HTTPException:
        raise
    except (FormError, ValueError):
        # Multipart parser errors and model validation errors may contain private input.
        raise HTTPException(422, _FORM_ERROR) from None
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "每份文件不能超过 25 MiB。")
    if not data:
        raise HTTPException(422, "文件为空，请重新选择。")
    return name, fields, data


async def _incoming(request: Request, user: Reviewer):
    # Check role before requesting multipart parsing or allocating temporary file buffers.
    if not _uploads.acquire(blocking=False):
        raise HTTPException(429, "正在处理其他文件，请稍后重试。", headers={"Retry-After": "5"})
    try:
        yield await _read_form(request)
    finally:
        _uploads.release()


@router.post("")
def upload(request: Request, db: Database, incoming=Depends(_incoming)):
    name, fields, raw = incoming
    digest = sha256(raw).hexdigest()
    if duplicate := _duplicate(db, digest):
        return duplicate

    # Parsing runs in a worker thread without holding a database connection.
    db.rollback()
    try:
        parsed = extract_document(name, raw)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from None

    # A large file can outlive the login or an engineer's role.
    user = engineer_required(current_user(optional_user(request, db)))
    # Passive PDF attachments never enter the archive. Keep the hash of the upload for deduplication.
    original = raw if parsed["original_available"] else b""
    doc = Document(**fields.model_dump(), **parsed, filename=name, digest=digest, original=original,
                   size=len(raw), chars=len(parsed["text"]), status="draft")
    return _record(db, user, doc, "upload")


@router.get("/{key}")
def detail(key: str, user: Reviewer, db: Database):
    return {"document": _get(db, key).view(detail=True)}


@router.get("/{key}/preview")
def preview(key: str, user: Reviewer, db: Database):
    doc = _get(db, key)
    return {"text": doc.text, "chars": doc.chars, "truncated": doc.truncated, "notice": doc.notice}


@router.get("/{key}/download")
def download(key: str, user: Reviewer, db: Database):
    doc = _get(db, key)
    if not doc.original_available:
        raise HTTPException(404, "本条资料仅保留提取文字，未保存原件。")
    return Response(doc.original, media_type="application/octet-stream", headers={
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "sandbox; default-src 'none'",
        "Content-Disposition": "attachment; filename=\"fixin-document\"; filename*=UTF-8''" + quote(doc.filename, safe=""),
    })


@router.post("/{key}")
def change(key: str, body: Change, user: Reviewer, db: Database):
    doc = _get(db, key)
    if body.revision != doc.revision:
        raise HTTPException(409, _CONFLICT)
    if body.action == "edit" and doc.status in ("draft", "withdrawn"):
        fields = body.fields.model_dump()
        if doc.status == "draft" and all(getattr(doc, k) == v for k, v in fields.items()):
            return {"document": doc.view(detail=True)}
        for name, value in fields.items():
            setattr(doc, name, value)
        doc.status = "draft"
    elif body.action == "approve" and doc.status == "draft":
        # Revalidate the saved version. A client cannot smuggle new text into approval.
        try:
            DocumentFields.model_validate(doc, from_attributes=True).ensure_publishable()
        except ValidationError:
            raise HTTPException(422, "请检查并重新保存文件信息。") from None
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        doc.status = "published"
    elif body.action == "withdraw" and doc.status == "published":
        doc.status = "withdrawn"
    else:
        raise HTTPException(409, _CONFLICT)
    return _record(db, user, doc, body.action, body.reason)
