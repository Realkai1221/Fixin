"""Bibliographic leads with links constructed from validated index identifiers."""

from html import unescape
import re
from urllib.parse import quote

from .research_net import CROSSREF, EUROPE_PMC, ResearchError

_LIMIT = 6


def _first(values):
    return values[0] if isinstance(values, list) and values else None


def _text(value, limit=240):
    if not isinstance(value, str):
        return ""
    # Index metadata may include inline markup or HTML entities in titles.
    text = re.sub(r"</?[a-zA-Z][^<>]{0,100}>", "", unescape(value[:4096]))
    text = " ".join(text.split())
    text = "".join(c for c in text if c.isprintable())
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _doi(value):
    if not isinstance(value, str):
        return ""
    value = value.strip()
    if (not value.isprintable() or not re.fullmatch(r"10\.[0-9]{4,9}/[^\s\\]{1,240}", value)
            or any(part in {".", ".."} for part in value.split("/"))):
        return ""
    return value


def _crossref_authors(authors):
    if not isinstance(authors, list):
        return ""
    names = []
    for a in authors[:3]:
        if isinstance(a, dict):
            name = " ".join(filter(None, [_text(a.get("given")), _text(a.get("family"))]))
            names.append(name or _text(a.get("name")))
    names = ", ".join(filter(None, names))
    return _text(names + (" 等" if names and len(authors) > 3 else ""), 140)


def _citation(provider, row):
    if provider == "crossref":
        title = _text(_first(row.get("title")))
        venue = _text(_first(row.get("container-title")), 150)
        authors = _crossref_authors(row.get("author"))
        issued = row.get("issued")
        year = _first(_first(issued.get("date-parts"))) if isinstance(issued, dict) else None
        doi = _doi(row.get("DOI"))
    else:
        title = _text(row.get("title"))
        venue = _text(row.get("journalTitle"), 150)
        authors = _text(row.get("authorString"), 140)
        year = row.get("pubYear")
        doi = _doi(row.get("doi"))
    if not title:
        return None
    if doi:
        url = "https://doi.org/" + quote(doi, safe="/:;()-._")
    elif provider == "europepmc":
        source, identifier = row.get("source"), row.get("id")
        if not (isinstance(source, str) and re.fullmatch("[A-Z]{2,8}", source)
                and isinstance(identifier, str) and re.fullmatch("[A-Za-z0-9_-]{1,64}", identifier)):
            return None
        url = f"https://europepmc.org/article/{source}/{identifier}"
    else:
        return None
    year = str(year) if isinstance(year, (str, int)) and re.fullmatch("[12][0-9]{3}", str(year)) else ""
    item = dict(title=title, url=url, doi=doi, venue=venue, authors=authors, year=year)
    return {key: value for key, value in item.items() if value}


async def search(provider: str, query: str, get_json) -> list[dict]:
    """One user-selected index per request. No fallback that exposes a query twice."""
    if provider == "crossref":
        data = await get_json(CROSSREF, {
            "query.title": query, "rows": _LIMIT, "select": "title,DOI,issued,author,container-title",
        })
        wrapper = data.get("message") if isinstance(data, dict) and data.get("status", "ok") == "ok" else None
        rows = wrapper.get("items") if isinstance(wrapper, dict) else None
    elif provider == "europepmc":
        data = await get_json(EUROPE_PMC, {
            "query": query, "format": "json", "pageSize": _LIMIT, "resultType": "lite",
        })
        wrapper = data.get("resultList") if isinstance(data, dict) and "error" not in data else None
        rows = wrapper.get("result") if isinstance(wrapper, dict) else None
    else:
        raise ResearchError("未知文献来源。", 422)
    if not isinstance(rows, list):
        raise ResearchError("检索服务返回了无法解析的数据，请稍后重试。", 502)
    found = {}
    for row in rows[:_LIMIT]:
        if isinstance(row, dict) and (item := _citation(provider, row)):
            found.setdefault(item["url"].casefold(), item)
    return list(found.values())
