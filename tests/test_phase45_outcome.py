"""Follow each website resolution path from an actual answer to a reusable lab case."""
from uuid import uuid4

from test_phase45_lab import lab


PRIVATE = "fixture-private-annotation"
NEW_ISSUE = dict(instrument="scope", model="FixinTest71", question="如何恢复测试配置丢失的布局？")


def post(client, path, **data):
    return client.post("/api/" + path, json=data).raise_for_status().json()


def check_case(reader, query, ticket, visible):
    """Library and diagnosis must agree, even after a previously cited case is revoked."""
    case_id = "case-" + ticket["id"]
    library = reader.get("/api/library").raise_for_status().json()["records"]
    answer = post(reader, "ask", **query)
    public_data = str((library, answer))
    assert PRIVATE not in public_data
    if not visible:
        assert case_id not in public_data
        if ticket["status"] == "approved":
            assert ticket["draft"]["solution"] not in public_data
        return
    case, = [row for row in library if row["id"] == case_id]
    assert case["kind"] == "approved"
    assert case["evidence"] == ticket["draft"]["evidence"]
    assert case["trust"]["tier"] == answer["sources"][0]["trust"]["tier"] == 1
    assert {"history", "reporter", "customer_feedback", "transcript"}.isdisjoint(case)
    assert answer["kind"] == "guide"
    assert answer["sources"][0]["id"] == case_id
    assert answer["body"] == case["answer"] == ticket["draft"]["solution"]


def test_self_service_from_manual_to_reviewed_case(tmp_path, monkeypatch):
    with lab(tmp_path, monkeypatch) as (_, student, other, engineer):
        query = dict(instrument="scope", model="Tektronix TBS1000B",
                     question="换成 10X 探头后，为什么电压读数相差十倍？")
        answer = post(student, "ask", **query, context=PRIVATE + "-original")
        assert answer["kind"] == "guide"
        assert answer["sources"][0]["kind"] == "manual"
        feedback = post(student, "feedback", **query, request_id=str(uuid4()),
                        feedback_token=answer["feedback_token"], outcome="solved", share=True,
                        context="通道 2", attempts=PRIVATE,
                        solution="复核通道的倍率配置。", evidence="复测两次显示一致。")["feedback"]
        feedback_url = "feedback/" + feedback["id"]
        draft = post(engineer, feedback_url + "/draft")["ticket"]
        ticket_url = "/api/tickets/" + draft["id"]
        linked = engineer.get(ticket_url).raise_for_status().json()["ticket"]
        assert linked["feedback"]["source_id"] == answer["sources"][0]["id"]
        assert linked["feedback"]["outcome"] == "solved"
        assert PRIVATE in linked["draft"]["attempts"]
        assert PRIVATE + "-original" not in str(linked)
        assert linked["draft"]["scope"] == "通道 2"
        assert other.get(ticket_url).status_code == 404
        assert draft["status"] == "draft"
        reviewed = {**query, "question": "通道 2 " + query["question"]}
        check_case(other, reviewed, draft, False)
        approved = post(engineer, "tickets/" + draft["id"] + "/review",
                        action="approve", revision=draft["revision"],
                        draft={"title": reviewed["question"], "question": reviewed["question"],
                               "attempts": "核对倍率"})["ticket"]
        check_case(other, reviewed, approved, True)
        post(student, feedback_url + "/revoke-share")
        check_case(other, reviewed, approved, False)


def test_escalation_through_engineer_reply_and_consent_withdrawal(tmp_path, monkeypatch):
    with lab(tmp_path, monkeypatch) as (_, student, other, engineer):
        assert post(student, "ask", **NEW_ISSUE)["kind"] == "refer"
        ticket = post(student, "tickets", **NEW_ISSUE, request_id=str(uuid4()), share=True,
                      transcript=PRIVATE, context="测试环境")["ticket"]
        path = "tickets/" + ticket["id"]
        reply = post(engineer, path + "/notes", revision=ticket["revision"],
                     message="重新载入已保存的布局。")["ticket"]
        check_case(other, NEW_ISSUE, reply, False)
        approved = post(engineer, path + "/review", action="approve", revision=reply["revision"],
                        draft={"solution": "重新载入已保存的布局。", "evidence": "重新打开后布局保持。",
                               "customer_feedback": PRIVATE})["ticket"]
        assert approved["draft"]["customer_feedback"] == PRIVATE
        assert other.get("/api/" + path).status_code == 404
        check_case(other, NEW_ISSUE, approved, True)
        other.cookies.clear()
        check_case(other, NEW_ISSUE, approved, False)
        post(student, path + "/revoke-share", revision=approved["revision"])
        check_case(student, NEW_ISSUE, approved, False)


def test_engineer_only_direct_entry(tmp_path, monkeypatch):
    with lab(tmp_path, monkeypatch) as (admin, student, _, engineer):
        for field in ({"engineer_entry": True}, {"engineer_entry": False},
                      {"customer_feedback": PRIVATE}, {"customer_feedback": ""}):
            payload = dict(**NEW_ISSUE, request_id=str(uuid4()), **field)
            assert student.post("/api/tickets", json=payload).status_code == 403
        ticket = post(engineer, "tickets", **NEW_ISSUE, request_id=str(uuid4()), share=True,
                      engineer_entry=True, customer_feedback=PRIVATE, context="测试环境",
                      solution="重新载入已保存的布局。", evidence="界面恢复。")["ticket"]
        assert ticket["engineer_entry"] is True
        assert ticket["draft"]["customer_feedback"] == PRIVATE
        check_case(student, NEW_ISSUE, ticket, False)
        approved = post(admin, "tickets/" + ticket["id"] + "/review", action="approve",
                        revision=ticket["revision"])["ticket"]
        check_case(student, NEW_ISSUE, approved, True)
