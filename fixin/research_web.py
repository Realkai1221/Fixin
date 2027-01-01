"""Web leads only. Never fetch a result URL or forward a post, answer or snippet."""

import re
from datetime import datetime, timezone
from html import unescape

from .research_net import BRAVE, STACK_EXCHANGE, ResearchError

_SITES = {"electronics": "Electrical Engineering", "physics": "Physics"}
_LIMIT = 6


def _malformed():
    raise ResearchError("检索服务返回了无法解析的数据，请稍后重试。", 502)


def _label(value):
    return unescape(value).strip() if isinstance(value, str) and len(value) <= 4096 else ""


def _question(site, item):
    # Rebuild the link from the known site and numeric ID, omitting slugs,
    # share identifiers and any tracking parameters.
    base = f"https://{site}.stackexchange.com/questions/"
    qid = item.get("question_id")
    if qid is not None and (type(qid) is not int or not 0 < qid < 10**18):
        return None
    if "link" in item:
        link = item["link"]
        if not isinstance(link, str) or not link.startswith(base):
            return None
        path_id = re.split(r"[/#?]", link[len(base):], maxsplit=1)[0]
        if not re.fullmatch(r"[1-9][0-9]{0,17}", path_id) or (qid is not None and str(qid) != path_id):
            return None
        qid = int(path_id)
    if qid is None:
        return None
    row = {"url": base + str(qid), "venue": f"{_SITES[site]} Stack Exchange"}
    owner = item.get("owner")
    if isinstance(owner, dict) and (name := _label(owner.get("display_name"))):
        row["authors"] = name
    created = item.get("creation_date")
    if type(created) is int and 0 < created <= datetime.now(timezone.utc).timestamp():
        row["year"] = str(datetime.fromtimestamp(created, timezone.utc).year)
    return row


async def search(provider: str, query: str, get_json, brave_key: str = "") -> list[dict]:
    if provider in _SITES:
        # Require an answer, without treating votes or acceptance as verification.
        data = await get_json(STACK_EXCHANGE, {
            "site": provider, "q": query, "answers": 1, "sort": "relevance",
            "order": "desc", "pagesize": _LIMIT,
        })
        if not isinstance(data, dict) or "error_id" in data or "error_name" in data:
            _malformed()
        items = data.get("items")
    elif provider == "brave":
        if not brave_key.strip():
            raise ResearchError("管理员尚未配置 Brave Search。")
        if len(query) > 600 or len(query.split()) > 75:
            raise ResearchError("请缩短 Brave Search 检索关键词。", 422)
        data = await get_json(BRAVE, {
            "q": query, "count": _LIMIT, "country": "ALL", "result_filter": "web",
            "search_lang": "zh-hans" if re.search(r"[\u3400-\u9fff]", query) else "en",
            "spellcheck": "false", "text_decorations": "false", "safesearch": "strict",
        }, {"X-Subscription-Token": brave_key})
        if not isinstance(data, dict) or data.get("type", "search") != "search" or "error" in data:
            _malformed()
        web = data.get("web")
        if web is None and data.get("type") == "search":
            return []  # Brave omits its nullable web section for some empty searches.
        if not isinstance(web, dict):
            _malformed()
        items = web.get("results")
    else:
        raise ResearchError("请选择有效的网络检索来源。", 422)

    if not isinstance(items, list):
        _malformed()
    leads = []
    for item in items[:_LIMIT]:
        if not isinstance(item, dict) or not (title := _label(item.get("title"))):
            continue
        if provider == "brave":
            # The shared API applies public-host and port checks to every link.
            url = item.get("url")
            if isinstance(url, str) and url.startswith("https://"):
                leads.append({"title": title, "url": url})
        elif row := _question(provider, item):
            leads.append({"title": title, **row})
    return leads
