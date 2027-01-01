"""An additional instrument lives only in the lab's published, model-specific records."""

from uuid import uuid4

from test_phase45_lab import lab

MODEL = "教学光谱仪 FXS-440"
ISSUE = {"instrument": "custom", "model": MODEL, "question": "演示记录没有标题，如何恢复？"}


def test_lab_model_suggestions_and_exact_matching(tmp_path, monkeypatch):
    with lab(tmp_path, monkeypatch) as (admin, reader, guest, engineer):
        guest.cookies.clear()
        fields = {
            "instrument": "custom", "model": MODEL, "authorized": "true",
            "title": "培训演示手册", "summary": ISSUE["question"], "conditions": "培训模式",
        }
        response = engineer.post("/api/documents", data=fields, files={"file": ("manual.txt", b"private")})
        doc = response.raise_for_status().json()["document"]
        path = "/api/documents/" + doc["id"]
        assert reader.get("/api/info").json()["custom_models"] == []
        admin.post(path, json={"action": "approve", "authorized": True, "revision": 1}).raise_for_status()
        assert reader.get("/api/info").json()["custom_models"] == [MODEL]
        assert guest.get("/api/info").json()["custom_models"] == []

        def ask(model):
            return reader.post("/api/ask", json={**ISSUE, "model": model}).raise_for_status().json()

        result = ask(MODEL)
        assert result["kind"] == "refer" and result["sources"][0]["kind"] == "document"
        for model in ("", "未知", "FXS-440", "教学功率计 FXS-440", "教学光谱仪 FXS-441"):
            assert ask(model)["sources"] == []
        admin.post(path, json={"action": "withdraw", "reason": "更新演示", "revision": 2}).raise_for_status()
        assert not ask(MODEL)["sources"]
        assert reader.get("/api/info").json()["custom_models"] == []


def test_shared_case_and_customer_feedback_are_separate(tmp_path, monkeypatch):
    with lab(tmp_path, monkeypatch) as (_, reader, _, engineer):
        private_note = "private-feedback"
        ticket = engineer.post("/api/tickets", json={
            **ISSUE, "share": True, "engineer_entry": True, "request_id": str(uuid4()),
            "context": "教学演示", "solution": "恢复模拟报告标题", "evidence": "两次复查通过",
            "customer_feedback": private_note,
        }).raise_for_status().json()["ticket"]
        path = "/api/tickets/" + ticket["id"] + "/review"
        review = {"action": "approve", "revision": 1}
        # A newly introduced private contact cannot be published, even by mistake.
        invalid = {**review, "draft": {"solution": "请联系 test@example.invalid"}}
        assert engineer.post(path, json=invalid).status_code == 422
        assert not reader.get("/api/info").json()["custom_models"]
        engineer.post(path, json=review).raise_for_status()
        response = reader.post("/api/ask", json={**ISSUE, "model": MODEL.lower()}).raise_for_status()
        assert response.json()["kind"] == "guide" and private_note not in response.text
        assert private_note not in reader.get("/api/library").text
        mismatch = reader.post("/api/ask", json={**ISSUE, "model": "教学功率计 FXS-440"}).json()
        assert mismatch["kind"] == "refer" and not mismatch["sources"]
        hazard = reader.post("/api/ask", json={**ISSUE, "context": "设备冒烟"}).json()
        assert hazard["safety_stop"] and not hazard["sources"] and not hazard["feedback_token"]


def test_outcome_can_be_reported_directly_on_a_live_library_entry(tmp_path, monkeypatch):
    with lab(tmp_path, monkeypatch) as (_, reader, guest, engineer):
        guest.cookies.clear()
        row = next(r for r in reader.get("/api/library").json()["records"] if r["kind"] == "manual")
        fields = dict(request_id=str(uuid4()), instrument=row["instrument"], model=row["model"],
                      source_id=row["id"], question="在练习记录中如何填写标题？",
                      solution="按培训计划重填标题", evidence="复核两次", outcome="solved", share=True)
        api = "/api/feedback/library"
        assert guest.post(api, json=fields).status_code == 401
        for change in ({"source_id": "missing"}, {"model": "another model"}):
            assert reader.post(api, json={**fields, **change}).status_code == 409
        for change in ({"source_title": "invented"}, {"answer_kind": "guide"}, {"feedback_token": "fake"}):
            assert reader.post(api, json={**fields, **change}).status_code == 422
        saved = reader.post(api, json=fields).raise_for_status().json()["feedback"]
        assert saved["answer_kind"] == "library" and saved["source_title"] == row["title"]
        assert reader.post(api, json=fields).json()["feedback"] == saved
        assert engineer.get("/api/feedback").json()["total"] == 1
        ticket = engineer.post(f"/api/feedback/{saved['id']}/draft", json={}).json()["ticket"]
        assert ticket["status"] == "draft" and ticket["question"] == fields["question"]
        assert ticket["draft"]["evidence"] == fields["evidence"]
        engineer.post("/api/curator/" + row["id"], json={
            "action": "retire", "revision": 0, "reason": "暂时停用演示条目"
        }).raise_for_status()
        assert reader.post(api, json={**fields, "request_id": str(uuid4())}).status_code == 409
