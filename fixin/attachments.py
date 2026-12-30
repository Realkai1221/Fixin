"""Private ticket evidence. Keep the original bytes, display metadata-free PNG previews."""

from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
from uuid import uuid4

from fastapi import APIRouter, Depends, Form, HTTPException, Response, UploadFile
from PIL import Image, ImageOps
from sqlalchemy import ForeignKey, LargeBinary, select
from sqlalchemy.orm import Mapped, Session, mapped_column
from sqlalchemy.orm.exc import StaleDataError

from .auth import User, current_user
from .db import Base, get_db
from .workflow import Ticket, _get_ticket

router = APIRouter(prefix="/api")
MAX_BYTES = 5 * 1024 * 1024
MAX_IMAGES = 6


class Attachment(Base):
    __tablename__ = "attachments"

    id: Mapped[str] = mapped_column(primary_key=True, default=lambda: str(uuid4()))
    ticket_id: Mapped[str] = mapped_column(ForeignKey(Ticket.id), index=True)
    created_at: Mapped[str]
    digest: Mapped[str]
    original: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)

    def view(self):
        return {"id": self.id, "name": f"现场图片 {self.id[:8]}", "url": f"/api/attachments/{self.id}"}


def _decode(raw: bytes) -> Image.Image:
    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as image:
            if max(image.size) > 8192 or image.width * image.height > 16_000_000:
                raise HTTPException(413, "图片不能超过 1600 万像素，长边不能超过 8192 像素。")
            if getattr(image, "n_frames", 1) != 1:
                raise HTTPException(422, "请上传单帧图片。")
            image.load()
            ImageOps.exif_transpose(image, in_place=True)
            preview = image.convert("RGBA" if image.has_transparency_data else "RGB")
            preview.info.clear()
            return preview
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "请上传可读取的 PNG、JPEG 或 WebP 图片。") from None


def _images(db: Session, ticket_id: str):
    return db.scalars(select(Attachment).where(
        Attachment.ticket_id == ticket_id
    ).order_by(Attachment.created_at)).all()


@router.get("/tickets/{ticket_id}/attachments")
def list_images(ticket_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    _get_ticket(db, user, ticket_id)
    return {"attachments": [image.view() for image in _images(db, ticket_id)]}


@router.post("/tickets/{ticket_id}/attachments")
def add_image(
    ticket_id: str, file: UploadFile, revision: int | None = Form(None, ge=1),
    user: User = Depends(current_user), db: Session = Depends(get_db),
):
    ticket = _get_ticket(db, user, ticket_id)
    if revision is not None and ticket.revision != revision:
        raise HTTPException(409, "工单已更新，请刷新后重试。")
    if ticket.status not in ("open", "draft"):
        raise HTTPException(409, "已结案的工单不能添加图片。")
    raw = file.file.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "每张图片不能超过 5 MiB。")
    digest = sha256(raw).hexdigest()
    images = _images(db, ticket_id)
    for image in images:
        if image.digest == digest:
            return {"attachment": image.view(), "ticket": ticket.view()}
    if len(images) >= MAX_IMAGES:
        raise HTTPException(409, "每张工单最多上传 6 张图片。")
    _decode(raw).close()
    now = datetime.now(timezone.utc).isoformat()
    image = Attachment(ticket_id=ticket_id, created_at=now, digest=digest, original=raw)
    db.add(image)
    # Version the parent in the same transaction to prevent concurrent approval or overflow.
    ticket.updated_at = now
    ticket.history = [*ticket.history, {"action": "attach", "actor": user.name, "at": now}]
    try:
        db.commit()
    except StaleDataError:
        db.rollback()
        raise HTTPException(409, "工单已更新，请刷新后重试。") from None
    return {"attachment": image.view(), "ticket": ticket.view()}


@router.get("/attachments/{image_id}")
def preview_image(image_id: str, user: User = Depends(current_user), db: Session = Depends(get_db)):
    image = db.get(Attachment, image_id)
    if image is None:
        raise HTTPException(404, "找不到该图片。")
    _get_ticket(db, user, image.ticket_id)
    buffer = BytesIO()
    with _decode(image.original) as preview:
        preview.save(buffer, format="PNG")
    return Response(buffer.getvalue(), media_type="image/png", headers={
        "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        "Content-Disposition": 'inline; filename="evidence.png"',
    })
