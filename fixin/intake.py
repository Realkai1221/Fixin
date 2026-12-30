"""Local, ephemeral analysis. Ticket attachments follow a separate authenticated path."""

from pathlib import PurePath
from threading import BoundedSemaphore
from typing import Literal

from anyio import fail_after
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field, FiniteFloat
from starlette.concurrency import run_in_threadpool

from .analysis_errors import InvalidInput, Unavailable
from .upload_guard import read_upload

router = APIRouter(prefix="/api")
# Limit simultaneous in-memory uploads, image decoding and spreadsheet expansion.
_slots = BoundedSemaphore(2)
_images = {".png": b"\x89PNG\r\n\x1a\n", ".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".webp": b"RIFF"}
_tables = {".csv", ".txt", ".json", ".xlsx", ".log"}


class Reading(BaseModel):
    label: str
    value: str


class Plot(BaseModel):
    x: str
    y: str
    points: list[tuple[FiniteFloat, FiniteFloat]] = Field(max_length=1000)


class Inspection(BaseModel):
    """Only these fields can leave the analyzer. No paths, raw file blobs or metadata."""
    kind: Literal["image", "series", "log"]
    text: str
    fields: list[Reading]
    warnings: list[str]
    instrument: Literal["awg", "scope", "dmm"] | None = None
    model: str | None = None
    chart: Plot | None = None
    spectrum: Plot | None = None
    columns: list[str] | None = None
    metrics: list[Reading] | None = None
    methods: list[str] | None = None


# Keep heavy numeric libraries and optional platform support off the startup path.
def inspect_image(data):
    from .vision import inspect_image as analyze
    return analyze(data)


def inspect_data(data, suffix, x, y):
    from .science import inspect_data as analyze
    return analyze(data, suffix, x, y)


def _analyze(data: bytes, filename: str, x: str, y: str) -> Inspection:
    # Never open a path from the client or trust a browser's guessed MIME type.
    suffix = PurePath(filename).suffix.lower()
    if suffix not in _images and suffix not in _tables:
        raise HTTPException(415, "仅支持 PNG、JPEG、WebP、CSV、TXT、JSON、XLSX 和 LOG 文件。")
    if not data:
        raise HTTPException(422, "文件为空，请重新选择。")
    if suffix in _images:
        if not data.startswith(_images[suffix]) or (suffix == ".webp" and data[8:12] != b"WEBP"):
            raise HTTPException(422, "图片内容与扩展名不符，请检查原始文件。")
        if x or y:
            raise HTTPException(422, "图片不支持选择数据列。")
    if suffix == ".xlsx" and not data.startswith(b"PK\x03\x04"):
        raise HTTPException(422, "请上传有效的 XLSX 工作簿。")
    try:
        result = inspect_image(data) if suffix in _images else inspect_data(data, suffix, x, y)
    except InvalidInput as exc:
        raise HTTPException(422, str(exc)) from None
    except Unavailable as exc:
        raise HTTPException(503, str(exc)) from None
    except (ValueError, OverflowError):
        raise HTTPException(422, "请检查文件格式和内容。") from None
    except Exception:
        raise HTTPException(503, "本地分析未完成，请检查文件或手动输入。") from None
    try:
        return Inspection.model_validate(result)
    except ValueError:
        raise HTTPException(503, "无法可靠地显示分析结果，请核对原始文件。") from None


@router.post("/inspect", response_model_exclude_none=True)
async def inspect(request: Request) -> Inspection:
    # The preview UI promises on-device processing, even if FIXIN_EXTRA_HOSTS
    # has been configured to expose other features on an internal network.
    if request.url.hostname not in {"localhost", "127.0.0.1"}:
        raise HTTPException(403, "请在此电脑的本机地址打开 Fixin 后再上传文件。")
    if not _slots.acquire(blocking=False):
        raise HTTPException(503, "本地分析繁忙，请稍后重试。")
    try:
        with fail_after(30):
            upload = await read_upload(request)
        return await run_in_threadpool(_analyze, *upload)
    except TimeoutError:
        raise HTTPException(408, "上传超时，请重试。") from None
    finally:
        _slots.release()
