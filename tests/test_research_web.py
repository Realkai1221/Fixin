"""Offline provider tests with synthetic titles, identifiers and payloads."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from fixin.research_net import BRAVE, STACK_EXCHANGE, ResearchError
from fixin.research_web import search


@pytest.mark.parametrize("site,venue", [
    ("electronics", "Electrical Engineering Stack Exchange"),
    ("physics", "Physics Stack Exchange"),
])
def test_question_links_and_attribution_only(site, venue):
    base = f"https://{site}.stackexchange.com/questions/"
    get_json = AsyncMock(return_value={
        "backoff": 8, "quota_remaining": 0,
        "items": [
            {"question_id": 71, "title": "A &amp; B", "body": "private body",
             "link": base + "71/example?tracking=1", "creation_date": 1704067200,
             "owner": {"display_name": "Alice &#38; Bob", "link": "private profile"}},
            {"title": "No owner", "question_id": 72, "creation_date": 10**40},
            {"title": "Link only", "link": base + "73"},
        ],
    })
    rows = asyncio.run(search(site, "test optics", get_json, "unrelated-key"))
    get_json.assert_awaited_once_with(STACK_EXCHANGE, {
        "site": site, "q": "test optics", "answers": 1, "order": "desc",
        "sort": "relevance", "pagesize": 6,
    })
    assert rows == [
        {"title": "A & B", "authors": "Alice & Bob", "venue": venue, "year": "2024", "url": base + "71"},
        {"title": "No owner", "venue": venue, "url": base + "72"},
        {"title": "Link only", "venue": venue, "url": base + "73"},
    ]


def test_stack_question_links_must_match_requested_site_and_id():
    items = [
        {"link": "https://electronics.stackexchange.com/questions/1"},
        {"link": "https://physics.stackexchange.com.example.org/questions/1"},
        {"link": "https://physics.stackexchange.com/questions/3", "question_id": 4},
        {"link": "https://physics.stackexchange.com/questions/../account"},
        {"question_id": True}, {"question_id": -1},
    ]
    get_json = AsyncMock(return_value={"items": [{"title": "Test", **item} for item in items]})
    assert asyncio.run(search("physics", "test", get_json)) == []


@pytest.mark.parametrize("query,language", [("示波器 探头", "zh-hans"), ("test meter", "en")])
def test_brave_token_and_result_projection(query, language):
    get_json = AsyncMock(return_value={"web": {"results": [
        {"title": "A &amp; B", "url": "https://example.org/1", "description": "untrusted excerpt"},
        {"title": "No TLS", "url": "http://example.org/2"},
        {"title": "Script", "url": "javascript:void(0)"},
        {"title": None, "url": "https://example.org/3"},
        {"title": "No URL"}, None,
    ]}})
    assert asyncio.run(search("brave", query, get_json, "fake-token")) == [
        {"title": "A & B", "url": "https://example.org/1"},
    ]
    url, params, headers = get_json.await_args.args
    assert url == BRAVE and headers == {"X-Subscription-Token": "fake-token"}
    assert params["q"] == query and params["search_lang"] == language
    assert params["count"] == 6 and params["result_filter"] == "web"
    assert params["spellcheck"] == "false" and params["text_decorations"] == "false"
    assert "fake-token" not in str(params)


@pytest.mark.parametrize("provider,query,key,status", [
    ("unsupported", "test", "fake", 422),
    ("brave", "test", " ", 503),
    ("brave", "a " * 76, "fake", 422),
])
def test_invalid_provider_or_key_never_calls_transport(provider, query, key, status):
    get_json = AsyncMock()
    with pytest.raises(ResearchError) as exc:
        asyncio.run(search(provider, query, get_json, key))
    assert exc.value.status == status
    get_json.assert_not_awaited()


@pytest.mark.parametrize("site,payload", [
    ("physics", None), ("electronics", {"items": "bad"}),
    ("physics", {"error_id": 400, "error_message": "sensitive", "items": []}),
    ("brave", {}), ("brave", {"type": "ErrorResponse", "error": "sensitive"}),
    ("brave", {"web": {"results": {}}}),
])
def test_malformed_provider_errors_are_redacted(site, payload):
    with pytest.raises(ResearchError) as exc:
        asyncio.run(search(site, "sensitive", AsyncMock(return_value=payload), "fake"))
    assert exc.value.status == 502 and "sensitive" not in str(exc.value)


def test_empty_brave_and_stack_page_limit():
    get_json = AsyncMock(return_value={"type": "search", "query": {}})
    assert asyncio.run(search("brave", "empty", get_json, "fake")) == []
    get_json.return_value = {"items": [{"title": "Test", "question_id": i} for i in range(1, 9)]}
    assert len(asyncio.run(search("physics", "test", get_json))) == 6
