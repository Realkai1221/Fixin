"""Short, in-memory speech clips for loopback clients with installed Apple models."""
import os
import platform
import subprocess
import sys
from threading import BoundedSemaphore
from typing import Literal

from anyio import fail_after
from fastapi import APIRouter, HTTPException, Request
from starlette.concurrency import run_in_threadpool

from .native import build_helper

router = APIRouter(prefix="/api")
_slot = BoundedSemaphore(1)
_SECOND = 16_000 * 2  # mono, 16-bit little-endian linear PCM


def _local(request):
    return request.url.hostname in {"localhost", "127.0.0.1"} and os.getenv("FIXIN_DICTATION") != "off"


def _run(option: str, data=b"") -> str:
    if sys.platform != "darwin" or int(platform.mac_ver()[0].split(".")[0] or 0) < 26:
        return ""
    helper = build_helper("Dictation")
    if not helper or not helper.is_absolute():
        return ""
    # Never place speech or transcriptions in command arguments or log output.
    try:
        out = subprocess.run([helper, option], input=data, timeout=45, check=True,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return out.stdout.decode().strip()
    except (OSError, subprocess.SubprocessError, UnicodeError):
        return ""


@router.get("/dictation")
def languages(request: Request):
    if not _local(request) or not _slot.acquire(blocking=False):
        return {"languages": []}
    try:
        choices = _run("--languages").split()
        return {"languages": [code for code in ("zh-CN", "en-US") if code in choices]}
    finally:
        _slot.release()


@router.post("/dictation")
async def transcribe(request: Request, language: Literal["en-US", "zh-CN"]):
    if not _local(request):
        raise HTTPException(403, "此实例未启用本机听写。")
    if request.headers.get("content-type") != "application/octet-stream":
        raise HTTPException(415, "需要单声道 16 kHz PCM 录音。")
    size = int(request.headers["content-length"])
    if not _SECOND <= size <= 30 * _SECOND or size % 2:
        raise HTTPException(413, "请录制 1 到 30 秒的语音。")
    if not _slot.acquire(blocking=False):
        raise HTTPException(503, "本机转写繁忙，请稍后重试。")
    try:
        clip = bytearray()
        with fail_after(15):
            async for chunk in request.stream():
                if len(clip) + len(chunk) > size:
                    raise HTTPException(413, "录音长度不符。")
                clip.extend(chunk)
        if len(clip) != size:
            raise HTTPException(422, "录音不完整。")
        text = await run_in_threadpool(_run, language, bytes(clip))
        if not text or len(text) > 900:
            raise HTTPException(422, "没有得到可用的本机转写，请尝试更短的语句，或手动输入。")
        return {"text": text}
    except TimeoutError:
        raise HTTPException(408, "录音传输超时。") from None
    finally:
        _slot.release()
