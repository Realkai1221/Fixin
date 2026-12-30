"""Local OCR of instrument displays. Keep pixels and draft text out of storage."""
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Lock

from fastapi import HTTPException
from PIL import Image

from .analysis_errors import InvalidInput, Unavailable
from .diagnostic_guard import hazard
from .native import build_helper
from .vision_identity import identify
from .vision_values import measurements

_MAX_TEXT = 4000
_ocr_lock = Lock()
_UNAVAILABLE = "本机文字识别不可用，请手动填写型号和读数。"


def extract_fields(text: str) -> dict:
    """Offer editable observations, never infer a fault from a picture."""
    result = identify(text)
    result["fields"].extend(measurements(text))
    return result


def _pixels(data: bytes) -> bytes:
    # Use the same still-image, format and pixel limits as private evidence.
    from .attachments import MAX_BYTES, _decode
    if len(data) > MAX_BYTES:
        raise InvalidInput("每张图片不能超过 5 MiB。")
    try:
        with _decode(data) as image:
            image.thumbnail((3072, 3072))
            # Avoid interpreting hidden pixels in transparent screenshots.
            with Image.new("RGB", image.size, "white") as rgb:
                rgb.paste(image, mask=image if image.mode == "RGBA" else None)
                buffer = BytesIO()
                rgb.save(buffer, "PNG", compress_level=1)
                return buffer.getvalue()
    except HTTPException as exc:
        raise InvalidInput(exc.detail) from None
    except (OSError, ValueError, TypeError, SyntaxError, OverflowError):
        raise InvalidInput("无法读取图片，请重新导出 PNG、JPEG 或 WebP。") from None


def _local(command, data: bytes) -> str:
    return subprocess.run(command, input=data, check=True, timeout=25,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8")


def _recognize(png: bytes) -> tuple[str, str]:
    if os.getenv("FIXIN_OCR", "").lower() == "off":
        raise Unavailable(_UNAVAILABLE)
    configured = os.getenv("FIXIN_VISION_BIN", "").strip()
    helper = Path(configured) if configured else (build_helper("Vision") if sys.platform == "darwin" else None)
    if helper and helper.is_absolute():
        try:
            return _local([helper], png), "Apple Vision"
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    tesseract = shutil.which("tesseract")
    if tesseract:
        try:
            installed = _local([tesseract, "--list-langs"], b"").splitlines()
            languages = [lang for lang in ("eng", "chi_sim") if lang in installed]
            if languages:
                command = [tesseract, "stdin", "stdout", "-l", "+".join(languages), "--psm", "11"]
                return _local(command, png), "Tesseract · " + " + ".join(languages)
        except (OSError, subprocess.SubprocessError, UnicodeError):
            pass
    raise Unavailable(_UNAVAILABLE)


def inspect_image(data: bytes) -> dict:
    """Read local screen text only. No waveform or wiring interpretation."""
    with _ocr_lock:
        raw, engine = _recognize(_pixels(data))
    text = "\n".join(" ".join(line.split()) for line in raw.splitlines() if line.strip())
    truncated = len(text) > _MAX_TEXT
    if truncated:
        # Exclude a cut-off reading, which could lose its unit, exponent or sign.
        text = text[:_MAX_TEXT].rpartition("\n")[0]
    result = extract_fields(text)
    # Retain a warning even if the excerpt ends before a safety indication.
    if hazard(raw):
        message = "识别到安全风险提示，请暂停排查并联系现场负责人。"
        result["fields"].insert(0, {"label": "安全风险", "value": message})
        result["warnings"].insert(0, message)
    if truncated:
        result["warnings"].append("文字较多，仅保留前 4000 字内的完整行。建议裁剪至仪器屏幕。")
    if not text:
        result["warnings"].append("没有读到文字，请重新拍摄或手动填写。")
    else:
        result["warnings"].append("请对照原图确认型号、正负号、小数点和单位（尤其是 Ω 和 µ）。仅识别文字，未分析接线或波形。")
    return {"kind": "image", "text": text, "methods": [f"本机文字识别 · {engine}"], **result}
