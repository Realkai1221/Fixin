"""Validate private archive requests and the fields engineers can publish."""

from pathlib import Path
import re
from typing import Literal
import unicodedata

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

from .instruments import Instrument
from .curator_fields import contains_hidden_text, contains_sensitive_text
from .document_extract import FORMATS
from .retrieval import compatible

Kind = Literal["manual", "paper", "note", "other"]
_MULTILINE = {"conditions", "summary", "question", "answer", "reason"}
_MAX_INT = 2**31 - 1
_DEVICE = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d|conin\$|conout\$)", re.I)
_UNSAFE_NAME = re.compile(r'[\\/:*?"<>|⁄∕⧵⧸]|%[a-f0-9]{2}', re.I)


def filename_safe(name: str) -> str:
    """Keep the exact filename for downloads. Reject ambiguous names instead of guessing a basename."""
    invalid = "请使用不含目录、隐藏字符或特殊符号的普通文件名。"
    if not isinstance(name, str) or not name or len(name) > 255 or contains_hidden_text(name):
        raise ValueError(invalid)
    if len(name.encode("utf-8")) > 255:
        raise ValueError("文件名超过 255 个 UTF-8 字节，请缩短后重试。")

    # Check compatibility forms too (e.g. full-width slashes, superscript COM ports).
    check = unicodedata.normalize("NFKC", name)
    if (check != check.strip() or check.startswith(".") or check.endswith(".")
            or _UNSAFE_NAME.search(check) or _DEVICE.fullmatch(check.partition(".")[0].rstrip())):
        raise ValueError(invalid)
    if Path(name).suffix.lower() not in FORMATS:
        raise ValueError("文件格式不支持，请选择 PDF、DOCX、TXT、Markdown、CSV 或 XLSX 文件。")
    return name


class _Request(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    @field_validator("*")
    @classmethod
    def clean_text(cls, value, info):
        if not isinstance(value, str):
            return value
        check = value
        if info.field_name in _MULTILINE:
            value = value.replace("\r\n", "\n").replace("\r", "\n")
            check = value.replace("\n", "").replace("\t", "")
        if contains_hidden_text(check):
            raise ValueError("请移除隐藏字符或不支持的控制字符。")
        return value.strip()


class Highlight(_Request):
    question: str = Field(default="", max_length=400)
    answer: str = Field(default="", max_length=2000)
    page: str = Field(default="", max_length=100)


class DocumentFields(_Request):
    instrument: Instrument
    kind: Kind = "manual"
    title: str = Field(default="", max_length=200)
    model: str = Field(default="", max_length=200)
    conditions: str = Field(default="", max_length=1000)
    summary: str = Field(default="", max_length=2000)
    highlights: list[Highlight] = Field(default_factory=list, max_length=12)

    def ensure_publishable(self) -> None:
        """Drafts may be incomplete. Check every field shared with signed-in readers."""
        if not (self.title and compatible(self.model, self.model) and self.conditions):
            raise ValueError("发布前请填写标题、具体仪器型号和适用条件。")
        if not self.summary and not self.highlights:
            raise ValueError("请填写摘要或至少一组完整问答。")
        values = [self.title, self.model, self.conditions, self.summary]
        for item in self.highlights:
            if not item.question or not item.answer:
                raise ValueError("请补全或移除未完成的问答。")
            values.extend((item.question, item.answer, item.page))
        if any(contains_sensitive_text(text) for text in values):
            raise ValueError("资料可能含有联系方式或凭据，请先脱敏并保存草稿。")


class Search(_Request):
    q: str = Field(default="", max_length=100)
    instrument: Instrument | Literal[""] = ""
    kind: Kind | Literal[""] = ""
    status: Literal["", "draft", "published", "withdrawn"] = ""
    offset: int = Field(default=0, ge=0, le=_MAX_INT)
    limit: int = Field(default=20, ge=1, le=50)


class Change(_Request):
    action: Literal["edit", "approve", "withdraw"]
    revision: int = Field(ge=1, le=_MAX_INT)
    fields: DocumentFields | None = None
    authorized: StrictBool = False
    reason: str = Field(default="", max_length=500)

    @model_validator(mode="after")
    def check_action(self):
        if (self.action == "edit") != (self.fields is not None):
            raise ValueError("请单独保存草稿，再审核已保存的版本。")
        if (self.action == "approve") != self.authorized:
            raise ValueError("发布时请确认资料授权和脱敏。")
        if (self.action == "withdraw") != bool(self.reason):
            raise ValueError("撤回时请填写原因。")
        return self
