"""An engineer's draft citation must stay out of automated evidence extraction."""

from types import SimpleNamespace


def test_quoted_reference_is_not_a_measurement(monkeypatch):
    from fixin import extraction, models

    transcript = "尝试：已核对培训模式"
    citation = "请查阅手册\n参考出处（请核对适用条件） 演示条目\n复测：参考值 200"
    ticket = SimpleNamespace(
        revision=1, status="draft", draft={}, original={"transcript": transcript},
        history=[{"action": "note", "message": citation}, {"action": "open"},
                 {"action": "note", "message": "条件：模拟教学界面"}],
    )
    prompts = []
    monkeypatch.setattr(extraction, "_get_ticket", lambda *args: ticket)
    monkeypatch.setattr(models, "info", lambda: {"available": True, "external": True})
    monkeypatch.setattr(models, "respond", lambda prompt, system: prompts.append(prompt) or "0")
    data = extraction.Extraction(revision=1, allow_external=True)
    out = extraction.extract("id", data, None, None)
    assert len(prompts) == 1 and transcript in prompts[0]
    assert "模拟教学界面" in prompts[0]
    assert "演示条目" not in prompts[0] and "200" not in prompts[0]
    assert not out["draft"].get("evidence")
