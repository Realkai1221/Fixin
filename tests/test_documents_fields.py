"""Archive validation stays independent of the database and web server."""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from fixin.document_fields import Change, DocumentFields, Search, filename_safe

FIELDS = {"instrument": "awg", "title": "仿真说明", "model": "AWG5000/7000",
          "conditions": "仅限仿真", "summary": "频率 1000000000 Hz，幅值 3.2 × 10⁻² V。"}
QA = {"question": "仿真标识在哪里？", "answer": "查看窗口标题。"}


@pytest.mark.parametrize("extension", ["pdf", "DOCX", "txt", "Md", "markdown", "csv", "XLSX"])
def test_download_name_preserves_spelling(extension):
    name = "仪器 50% (修订版 1.2)." + extension
    assert filename_safe(name) == name


def test_download_name_byte_limit():
    assert filename_safe("测" * 83 + "ab.pdf").endswith("ab.pdf")
    with pytest.raises(ValueError, match="255"):
        filename_safe("测" * 84 + ".txt")


@pytest.mark.parametrize("name", [
    None, b"file.txt", "", ".", "..", ".pdf", ".hidden.txt", "pdf", "test.pdf.exe", "test.exe",
    " file.txt", "file.txt ", "a.txt.", "/file.txt", "../a.txt", "a/b.txt", r"a\b.txt", r"C:\test.txt",
    "a∕b.csv", "a／b.csv", "a＼b.md", "CON.txt", "nul .txt", "LPT9.v2.pdf", "COM¹.txt", "aux.txt",
    "a:b.pdf", 'a".txt', "<a>.txt", "a%0D%0A.txt", "a%2fb.txt", "a\nb.txt", "a\x00.txt",
    "a\u202eexe.txt", "a\u200b.txt", "a\udfff.txt", "a\u2029.txt",
])
def test_reject_ambiguous_filename_without_echo(name):
    with pytest.raises(ValueError) as error:
        filename_safe(name)
    if isinstance(name, str) and len(name) > 2:
        assert name not in str(error.value)


def test_draft_and_revalidated_record():
    draft = DocumentFields(instrument="dmm")
    assert draft.model_dump() == {"instrument": "dmm", "kind": "manual", "model": "", "title": "",
                                  "conditions": "", "summary": "", "highlights": []}
    with pytest.raises(ValueError):
        draft.ensure_publishable()
    fields = DocumentFields(**FIELDS)
    fields.ensure_publishable()
    # Simulate approval of the persisted metadata without reading the private archive fields.
    record = SimpleNamespace(**{**FIELDS, "summary": ""}, highlights=[QA], filename="private.pdf")
    saved = DocumentFields.model_validate(record, from_attributes=True)
    saved.ensure_publishable()
    assert saved.model_dump()["highlights"] == [{**QA, "page": ""}]
    assert "filename" not in saved.model_dump()


@pytest.mark.parametrize("updates", [
    {"title": " "}, {"conditions": "\r\n\t"}, {"model": "　"}, {"model": "通用"}, {"model": "Unknown"},
    {"summary": ""},
    {"highlights": [{}]}, {"highlights": [QA, {"answer": "未完"}]},
    {"highlights": [{"question": "问", "page": "3"}]},
])
def test_partial_records_can_be_saved_but_not_published(updates):
    draft = DocumentFields.model_validate({**FIELDS, **updates})
    with pytest.raises(ValueError):
        draft.ensure_publishable()


@pytest.mark.parametrize("field", ["title", "model", "conditions", "summary", "question", "answer", "page"])
def test_private_content_in_any_published_field_is_blocked(field):
    personal = "reviewer@example.invalid"
    updates = {field: personal} if field in FIELDS else {"highlights": [{**QA, field: personal}]}
    draft = DocumentFields.model_validate({**FIELDS, **updates})
    with pytest.raises(ValueError, match="脱敏") as error:
        draft.ensure_publishable()
    assert personal not in str(error.value)


def test_credential_marker_in_reviewed_text():
    draft = DocumentFields(**{**FIELDS, "summary": "API key：example"})
    with pytest.raises(ValueError, match="脱敏"):
        draft.ensure_publishable()


def test_preserve_notation_and_normalize_multiline_pastes():
    draft = DocumentFields(**{**FIELDS, "summary": " 10⁻² µV\r\n模拟记录\r核对 "}, highlights=[QA])
    assert draft.summary == "10⁻² µV\n模拟记录\n核对"
    draft.ensure_publishable()


@pytest.mark.parametrize("updates", [
    {"instrument": "all"}, {"kind": "web"}, {"model": None}, {"title": "多\n行"},
    {"title": "文" * 201}, {"model": "a" * 201}, {"summary": "a" * 2001}, {"conditions": "b" * 1001},
    {"summary": "私有内容\u2066"}, {"highlights": [QA] * 13}, {"highlights": [{"question": "a" * 401}]},
    {"highlights": [{"answer": "a" * 2001}]}, {"highlights": [{"page": "p" * 101}]},
    {"highlights": [{"page": "1\n2"}]}, {"highlights": [{"answer": "\x00"}]},
    {"highlights": [{"text": "私有内容"}]}, {"actor_id": "私有内容"},
])
def test_invalid_metadata_rejected_on_save(updates):
    with pytest.raises(ValidationError) as error:
        DocumentFields.model_validate({**FIELDS, **updates})
    assert "私有内容" not in str(error.value)


def test_search_defaults_and_valid_options():
    assert Search().model_dump() == dict(q="", instrument="", kind="", status="", offset=0, limit=20)
    search = Search(q=" 5%_ ", instrument="hall", kind="note", status="withdrawn", offset=10, limit=50)
    assert search.q == "5%_"


@pytest.mark.parametrize("updates", [
    {"instrument": "other"}, {"kind": "unknown"}, {"status": "deleted"}, {"offset": -1},
    {"offset": 2**31}, {"limit": 51}, {"limit": 0}, {"limit": True}, {"limit": "10"},
    {"q": "a" * 101}, {"q": "a\u200db"}, {"q": "\x00"}, {"q": "a\nb"}, {"raw": True},
])
def test_private_search_validates_pagination_and_text(updates):
    with pytest.raises(ValidationError):
        Search.model_validate(updates)


def test_separate_actions_and_normalized_audit_reason():
    assert Change(action="edit", revision=1, fields=FIELDS).fields.model == FIELDS["model"]
    assert Change(action="approve", revision=2, authorized=True).fields is None
    assert Change(action="withdraw", revision=3, reason=" 版本错误 ").reason == "版本错误"


@pytest.mark.parametrize("updates", [
    {"action": "delete"}, {"action": "edit"}, {"action": "edit", "fields": FIELDS, "authorized": True},
    {"action": "approve"}, {"action": "approve", "authorized": "true"}, {"action": "approve", "authorized": 1},
    {"action": "approve", "authorized": True, "fields": FIELDS}, {"action": "withdraw", "reason": "  "},
    {"reason": "a" * 501}, {"reason": "a\u202eb"}, {"revision": 0}, {"revision": 2**31},
    {"revision": True}, {"revision": "1"}, {"revision": 1.0}, {"actor": "other"},
])
def test_invalid_change(updates):
    body = {"action": "withdraw", "revision": 1, "reason": "复核"}
    if "action" in updates:
        del body["reason"]
    with pytest.raises(ValidationError):
        Change.model_validate({**body, **updates})
