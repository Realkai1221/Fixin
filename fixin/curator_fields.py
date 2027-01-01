"""Engineer-authored reference metadata. Links are checked locally, never fetched."""

import re
from typing import Literal
from unicodedata import category, normalize
from urllib.parse import unquote, urlsplit

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, field_validator

from .instruments import Instrument
from .retrieval import compatible


_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_PRIVATE = (".localhost", ".localdomain", ".local", ".lan", ".home", ".internal", ".onion", ".arpa")
_SECRET = re.compile(
    r"(?:(?<![a-z0-9])(?:api[-_ ]?key|(?:access|refresh|auth|id)?[-_ ]?token|password|passwd|secret|"
    r"authorization|cookie|client[-_ ]?secret)|密码|口令|密钥|令牌)\s*[:=]\s*\S"
    r"|(?<![a-z0-9])(?:bearer\s+\S+|(?:sk-|gh[pousr]_|github_pat_)[a-z0-9_-]{12,})"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY|https?://[^/\s]+:[^/\s]+@"
    r"|[?&#;](?:[\w-]*(?:token|secret|signature|password|key|credential)|pwd|sig|auth|session(?:[-_]?id)?|code)\s*=",
    re.I,
)
_CONTACT = re.compile(
    r"[\w.+-]@[\w.-]+\.[^\W\d_]{2,}"
    r"|(?<!\d)(?:1[3-9]\d[ -]?\d{4}[ -]?\d{4}|\(?\d{3}\)?[ -]\d{3}[ -]\d{4}|0\d{2,3}[ -]\d{7,8})(?!\d)"
    r"|(?<!\d)\+\d{1,3}[ -]?(?:\(?\d\)?[ -]?){7,14}(?!\d)"
    r"|(?:(?:电话|手机|微信)(?:号码?)?|姓名|联系人|\bcontact name|\bfull name|\bphone|\bmobile|\btel)\s*[:=]\s*\S",
    re.I,
)


def contains_sensitive_text(value: str) -> bool:
    """Catch obvious disclosure mistakes. Reviewers must still check the entire text."""
    text = normalize("NFKC", unquote(value))
    return bool(_SECRET.search(text) or _CONTACT.search(text))


def contains_hidden_text(value: str) -> bool:
    """Reject control/format codes and characters that can masquerade as blank entries."""
    return any(category(c) in {"Cc", "Cf", "Cs", "Zl", "Zp"} or c in "\u034f\u115f\u1160\u2800\u3164\uffa0"
               for c in value)


class CuratedFields(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)

    instrument: Instrument
    origin: Literal["paper", "web", "manual"]
    title: str = Field(min_length=1, max_length=400)
    url: str = Field(min_length=1, max_length=2048)
    model: str = Field(default="", max_length=200)
    provider: str = Field(default="", max_length=120)
    year: str = Field(default="", pattern=r"^(?:[0-9]{4})?$")
    page: str = Field(default="", max_length=120)
    question: str = Field(default="", max_length=500)
    conditions: str = Field(default="", max_length=1600)
    answer: str = Field(default="", max_length=2000)
    evidence: str = Field(default="", max_length=1200)
    keywords: str = Field(default="", max_length=300)

    @field_validator("*", mode="before")
    @classmethod
    def clean_text(cls, value, info):
        if isinstance(value, str):
            value = value.strip().replace("\r\n", "\n").replace("\r", "\n")
            check = value
            if info.field_name in {"question", "conditions", "answer", "evidence"}:
                check = value.replace("\n", "").replace("\t", "")
            if contains_hidden_text(check):
                raise ValueError("请移除隐藏字符或控制字符。")
        return value

    @field_validator("provider")
    @classmethod
    def check_provider(cls, value: str) -> str:
        if "brave" in normalize("NFKC", value).casefold():
            raise ValueError("Brave 搜索结果仅供查看，不能保存。")
        return value

    @field_validator("url")
    @classmethod
    def public_url(cls, value: str) -> str:
        """Require a DNS name and standard HTTPS port for browser links. Do not resolve DNS."""
        message = "请使用公开 HTTPS 链接，移除账户、密钥和私人信息。"
        if (not isinstance(value, str) or len(value) > 2048 or "\\" in value
                or any(c.isspace() for c in value) or re.search(r"%(?![a-f0-9]{2})", value, re.I)):
            raise ValueError(message)
        try:
            parsed = urlsplit(value)
            link = HttpUrl(value)
            decoded = unquote(value, errors="strict")
        except ValueError:
            raise ValueError(message) from None
        host = link.host or ""
        if (
            parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
            or link.port != 443 or len(host) > 253 or not _HOST.fullmatch(host) or host.endswith(_PRIVATE)
            or contains_hidden_text(decoded) or contains_sensitive_text(decoded)
        ):
            raise ValueError(message)
        return value

    def ensure_publishable(self) -> None:
        if not compatible(self.model, self.model):
            raise ValueError("发布前请填写具体仪器型号。")
        if not all((self.question, self.conditions, self.answer, self.evidence)):
            raise ValueError("发布前请补齐问题、适用条件、解答和依据。")
        if any(contains_sensitive_text(text) for text in self.model_dump().values()):
            raise ValueError("发布前请移除联系方式、密钥和私人信息。")
