"""A search result can supplement a matching manual only after local review."""
import pytest

from test_phase45_lab import capture_model_calls, lab


def library_urls(client):
    return {row["source_url"] for row in client.get("/api/library").json()["records"]}


@pytest.mark.parametrize("origin,provider,tier", [("paper", "crossref", 2), ("web", "electronics", 3)])
def test_reviewed_search_lead_alongside_manual(tmp_path, monkeypatch, origin, provider, tier):
    with lab(tmp_path, monkeypatch) as (admin, student, guest, engineer):
        from fixin import research_net

        guest.cookies.clear()
        title = "示例对照记录中的示波器探头倍率"

        async def fake_index(url, params):
            if origin == "paper":
                assert url == research_net.CROSSREF
                return {"message": {"items": [{"title": [title], "DOI": "10.9999/fixin-test-probe"}]}}
            assert url == research_net.STACK_EXCHANGE
            return {"items": [{"title": title, "question_id": 999777}]}

        monkeypatch.setenv("FIXIN_RESEARCH", "on")
        monkeypatch.setattr(research_net, "get_json", fake_index)
        search = {"kind": origin, "provider": provider, "query": "probe attenuation", "consent": True}
        lead, = engineer.post("/api/research", json=search).json()["results"]
        assert lead["tier"] == tier and lead["url"] not in library_urls(student)

        query = {"instrument": "scope", "model": "TBS1000B",
                 "question": "换成 10X 探头后，为什么电压读数相差十倍？"}
        fields = {name: lead[name] for name in ("title", "provider", "url", "origin")}
        fields.update(query, conditions="仅限示例记录中的回放画面。", answer="附图提供了倍率对照。",
                      evidence="原文图二列出了两组读数。")
        draft = engineer.post("/api/curator", json=fields).json()["record"]
        path = f"/api/curator/{draft['id']}"

        # Positive control: the public manual can normally use the opted-in selector.
        calls = capture_model_calls(monkeypatch)
        opted_in = {**query, "allow_external": True}
        before = student.post("/api/ask", json=opted_in).json()
        assert before["kind"] == "guide" and not before["leads"] and calls
        calls.clear()

        approve = {"action": "approve", "revision": draft["revision"]}
        active = admin.post(path, json=approve).json()["record"]
        records = student.get("/api/library").json()["records"]
        row, = [r for r in records if r["id"] == active["id"]]
        assert row["source_url"] == lead["url"] and row["trust"]["tier"] == tier
        answer = student.post("/api/ask", json=opted_in).json()
        assert not calls and answer["leads"] == [row]
        for field in ("kind", "sources", "body"):
            assert answer[field] == before[field]

        assert lead["url"] not in library_urls(guest)
        other = {**query, "model": "DemoScope777"}
        for client, request in ((guest, query), (student, other)):
            result = client.post("/api/ask", json=request).json()
            assert not result["leads"] and title not in str(result)

        withdraw = {"action": "withdraw", "revision": active["revision"], "reason": "更正来源"}
        assert engineer.post(path, json=withdraw).status_code == 200
        assert lead["url"] not in library_urls(student)
        assert not student.post("/api/ask", json=query).json()["leads"]
