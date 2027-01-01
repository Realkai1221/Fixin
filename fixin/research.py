"""Explicit keyword searches. Results are unverified, transient leads, never answers."""

import os
import re
import unicodedata
from datetime import datetime, timezone
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, StrictBool

from . import auth, research_net, research_papers, research_web
from .curator_fields import CuratedFields, contains_hidden_text, contains_sensitive_text

router = APIRouter(prefix="/api/research")
_MAX_QUERY = 160
# Each entry defines the audience for the keywords and the permitted link hosts.
_PROVIDERS = {
    "crossref": ("paper", "Crossref", research_net.CROSSREF, {"doi.org"}),
    "europepmc": ("paper", "Europe PMC", research_net.EUROPE_PMC, {"europepmc.org", "doi.org"}),
    "electronics": ("web", "Stack Exchange · 电子工程", research_net.STACK_EXCHANGE, {"electronics.stackexchange.com"}),
    "physics": ("web", "Stack Exchange · 物理", research_net.STACK_EXCHANGE, {"physics.stackexchange.com"}),
    "brave": ("web", "Brave Search", research_net.BRAVE, None),
}
_PRIVATE = re.compile(
    r"@|://|\bwww\.|(?:\d[ .()\-]*){10}|\b(?:\d{1,3}\.){3}\d{1,3}\b|"
    r"\b(?:password|passphrase|cookie|bearer|authorization|api[-_ ]?key|secret|token)\s*[:= ]|"
    r"\b(?:serial(?: number)?|s/?n)(?:\s*[:=#]|\s+[a-z_-]*\d)|"
    r"\b(?:sk[-_]|gh[pousr]_|github_pat_)[a-z0-9_-]{8,}|"
    r"密码|密钥|序列号|(?:^|\s)(?:/[a-z]+/|[a-z]:\\)", re.I
)


class Search(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    kind: Literal["paper", "web"]
    provider: str | None = Field(default=None, max_length=24)
    query: str = Field(min_length=2, max_length=_MAX_QUERY)
    consent: StrictBool


def _enabled():
    return os.getenv("FIXIN_RESEARCH", "on").strip().lower() in {"1", "on", "yes", "true"}


def _brave_key():
    key = os.getenv("FIXIN_BRAVE_API_KEY", "").strip()
    return key if re.fullmatch(r"[!-~]{1,512}", key) else ""


@router.get("/providers")
def providers(user=Depends(auth.optional_user)):
    options = []
    for key, (kind, name, endpoint, _) in _PROVIDERS.items():
        reason = ""
        if not _enabled():
            reason = "本实验室已关闭联网检索。"
        elif key == "brave" and not _brave_key():
            reason = "管理员尚未配置 Brave Search。"
        elif key == "brave" and user is None:
            reason = "登录后可使用 Brave Search。"
        options.append({"id": key, "kind": kind, "name": name, "domain": urlsplit(endpoint).hostname,
                        "available": not reason, "reason": reason})
    return {"providers": options, "max_length": _MAX_QUERY}


def _public_url(value, hosts):
    # These are browser links only. The server never fetches a returned URL.
    if (not isinstance(value, str) or len(value) > 2048 or not value.startswith("https://")
            or "\\" in value or any(c.isspace() or not c.isprintable() for c in value)):
        return None
    try:
        # Apply the same private-link checks used when an engineer files a draft.
        url = HttpUrl(CuratedFields.public_url(value))
    except ValueError:
        return None
    if len(str(url)) > 2048 or (hosts and url.host not in hosts):
        return None
    return str(url)


def _text(value, limit):
    if not isinstance(value, str):
        return ""
    clean = "".join(c for c in value if c.isprintable() or c.isspace())
    return " ".join(clean.split())[:limit].strip()


def _leads(provider, rows):
    kind, name, _, hosts = _PROVIDERS[provider]
    seen = set()
    leads = []
    for row in rows:
        title = _text(row.get("title"), 400)
        url = _public_url(row.get("url"), hosts)
        if not url or not title or url in seen:
            continue
        seen.add(url)
        item = {"origin": kind, "tier": 2 if kind == "paper" else 3,
                "provider": name, "title": title, "url": url}
        if provider == "brave":
            item["display_only"] = True
        for field, limit in (("year", 4), ("authors", 240), ("venue", 180), ("doi", 256)):
            if value := _text(row.get(field), limit):
                item[field] = value
        leads.append(item)
        if len(leads) == 6:
            break
    return leads


@router.post("")
async def search(data: Search, user=Depends(auth.optional_user)):
    if not _enabled():
        raise HTTPException(403, "本实验室已关闭联网检索。")
    if not data.consent:
        raise HTTPException(422, "请先确认本次要发给检索服务的关键词。")
    provider = data.provider if data.provider is not None else ("crossref" if data.kind == "paper" else "electronics")
    if provider not in _PROVIDERS or _PROVIDERS[provider][0] != data.kind:
        raise HTTPException(422, "请选择与检索类型匹配的来源。")
    query = data.query.strip()
    if (len(query) < 2 or not data.query.isprintable() or contains_hidden_text(query)
            or contains_sensitive_text(query) or _PRIVATE.search(unicodedata.normalize("NFKC", query))):
        raise HTTPException(422, "请只填写公开的单行关键词，移除个人信息、序列号、链接及密钥。")
    key = ""
    if provider == "brave":
        if user is None:
            raise HTTPException(401, "请先登录。")
        key = _brave_key()
        if not key:
            raise HTTPException(503, "管理员尚未配置 Brave Search。")
    try:
        if data.kind == "paper":
            rows = await research_papers.search(provider, query, research_net.get_json)
        else:
            rows = await research_web.search(provider, query, research_net.get_json, key)
    except research_net.ResearchError as exc:
        headers = {"Retry-After": str(exc.retry_after)} if exc.retry_after else None
        raise HTTPException(exc.status, str(exc), headers=headers) from None
    return {"results": _leads(provider, rows), "provider": _PROVIDERS[provider][1],
            "retrieved_at": datetime.now(timezone.utc).isoformat()}
