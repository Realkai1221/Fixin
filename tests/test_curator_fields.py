"""Draft validation and the stricter boundary before publication."""

import pytest
from pydantic import ValidationError

from fixin.curator_fields import CuratedFields, contains_sensitive_text


DRAFT = dict(instrument="scope", origin="paper", title=" 光标间距 ", url="https://example.org/markers")
READY = dict(**DRAFT, model="Demo100", question="间距为何跳格？", conditions="回放模式",
             answer="核对显示单位。", evidence="参见图 1。")


def test_normalize_without_altering_the_reference_or_physics_text():
    link = "https://doi.org/10.1234/abc%20def?year=2025#page=7"
    draft = CuratedFields(**{**DRAFT, "url": f"  {link} ", "year": " 2025 "})
    assert (draft.title, draft.url, draft.year, draft.model) == ("光标间距", link, "2025", "")
    ready = CuratedFields(**{**READY, "answer": " 2 μs\r\n+1.25 V  "})
    assert ready.answer == "2 μs\n+1.25 V"
    assert ready.ensure_publishable() is None


@pytest.mark.parametrize("override", [
    {"instrument": "other"}, {"origin": "verified"}, {"title": " \t"}, {"title": "a" * 401},
    {"year": "２０２５"}, {"year": 2025}, {"published": True}, {"conditions": "a" * 1601},
    {"provider": "BRAVE Search"}, {"provider": "Ｂｒａｖｅ"}, {"provider": "Br\nave"},
    {"title": "\u200b"}, {"page": "1\x00"},
])
def test_reject_invalid_drafts_and_display_only_sources(override):
    with pytest.raises(ValidationError):
        CuratedFields(**{**DRAFT, **override})


@pytest.mark.parametrize("url", [
    "http://example.org", "javascript:alert(1)", "https:///example.org", "https://@example.org",
    "https://user:pass@example.org", "https://local", "https://lab.localhost", "https://lab.internal",
    "https://localhost.localdomain",
    "https://127.1", "https://2130706433", "https://[::1]", "https://10.1.1.1", "https://lab.lan.",
    "https://bad..example.org", "https://example.org:8080", "https://example.org\\@public.org",
    "https://example.org/a b", "https://example.org/%0d", "https://example.org/?api%5fkey=secret",
    "https://example.org/#access_token=secret", "https://example.org/?X-Amz-Signature=secret",
    "https://example.org/?user_key=secret", "https://example.org/#session_id=secret",
    "https://example.org/%ff", "https://example.org/%zz",
    "https://example.org/user%40example.org", "https://example.org/" + "x" * 2048,
])
def test_reject_nonpublic_or_sensitive_links_even_in_drafts(url):
    with pytest.raises(ValidationError) as exc:
        CuratedFields(**{**DRAFT, "url": url})
    assert url not in str(exc.value)


@pytest.mark.parametrize("field", ["model", "question", "conditions", "answer", "evidence"])
def test_partial_draft_stays_private(field):
    draft = CuratedFields(**{**READY, field: "未知" if field == "model" else " \n"})
    with pytest.raises(ValueError, match="发布前"):
        draft.ensure_publishable()


@pytest.mark.parametrize("text", [
    "联系 user@example.org", "姓名：张同学", "138 0013 8000", "+44 20 7946 0000", "(555) 010-1234",
    "密钥：placeholder", "API_KEY=placeholder", "Bearer placeholder", "sk-abcdefghijklmnop",
    "链接 https://example.org/?user=name%40example.org", "链接 https://user:pass@example.org",
])
def test_sensitive_publish_errors_do_not_repeat_the_value(text):
    assert contains_sensitive_text(text)
    draft = CuratedFields(**READY, keywords=text)
    with pytest.raises(ValueError, match="发布前") as exc:
        draft.ensure_publishable()
    assert text not in str(exc.value)


def test_scientific_numbers_and_public_identifiers_are_allowed():
    assert not contains_sensitive_text("DMM 34460A @10.3 MHz，+10.3 V，图 3，DOI 10.1016/1234567890")
    assert not contains_sensitive_text("https://example.org/noise-task-introduction")
