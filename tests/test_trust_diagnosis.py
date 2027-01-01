"""Exercise applicability and privacy at the boundary between retrieval and diagnosis."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from fixin import models
from fixin.diagnose import Question, diagnose, select_evidence
from fixin.trust import decorate

SEEDS = json.loads((Path(__file__).parents[1] / "data/library.json").read_text(encoding="utf-8"))
USB = next(r for r in SEEDS if r["id"] == "a8116d853cd547")
FORUM = next(r for r in SEEDS if r["id"] == "88704fd504e43f")


@pytest.fixture(autouse=True)
def external_model(monkeypatch):
    monkeypatch.setattr(models, "info", lambda: {"available": True, "external": True})
    monkeypatch.setattr(models, "respond", lambda *_: pytest.fail("Unexpected model disclosure"))


def question(row, **changes):
    fields = {k: row[k] for k in ("instrument", "model", "question")}
    return Question(**{**fields, **changes})


def assess(answer, status):
    info = answer["assessment"]
    assert info["status"] == answer["kind"] == status
    assert all(info[key].strip() for key in ("label", "reason", "model", "conditions", "retest"))
    if answer["sources"]:
        assert info["retest"] == decorate(answer["sources"][0])["trust"]["retest"]
    return info


def test_generator_conditions_change_applicability_without_changing_provenance():
    q = Question(instrument="awg", model="AWG5000", question="2 Vpp 实测 4 Vpp", setup="yes")
    unknown = assess(diagnose(q, SEEDS), "ask")
    matched = diagnose(q.model_copy(update={"load": "matched"}), SEEDS)
    assess(matched, "refer")
    assert matched["safety_stop"] is False
    assert not matched["sources"]
    guide = diagnose(q.model_copy(update={"load": "high"}), SEEDS)
    info = assess(guide, "guide")
    assert "1 MΩ" in info["conditions"]
    assert info["conditions"] != unknown["conditions"]
    assert decorate(guide["sources"][0])["trust"]["tier"] == 1
    # A catalog ID alone does not authenticate a replacement link.
    forum = dict(guide["sources"][0], source_url="https://forums.example.org/awg")
    assert diagnose(q.model_copy(update={"load": "high"}), [forum])["kind"] == "refer"


def test_simulation_is_explicitly_scoped_to_simulated_readings():
    q = Question(instrument="hall", model="DH4512NJ", question="四次换向怎么计算霍尔电压？")
    simulated = diagnose(q.model_copy(update={"origin": "simulation"}), SEEDS)
    assert "仿真" in assess(simulated, "guide")["label"]
    assert decorate(simulated["sources"][0])["trust"]["tier"] is None
    hardware = diagnose(q.model_copy(update={"origin": "hardware"}), SEEDS)
    assess(hardware, "refer")
    assert not hardware["sources"]


def test_local_case_needs_model_and_retest_even_with_explicit_cloud_opt_in():
    case = dict(USB, kind="approved", source_url="", evidence="复测三次，均可读取。")
    q = question(case, allow_external=True)
    guide = assess(diagnose(q, [case]), "guide")
    assert "本次仍需验证" in guide["retest"]
    missing = assess(diagnose(question(case, model=""), [case]), "refer")
    assert missing["model"] != guide["model"]
    assess(diagnose(q, [dict(case, evidence="")]), "refer")


@pytest.mark.parametrize("kind,origin", [
    ("curated", "paper"), ("curated", "web"), ("curated", "manual"),
    ("document", "paper"), ("document", "manual"), ("document", "note"), ("document", "other"),
])
def test_published_supplements_are_only_local_leads(kind, origin):
    lead = dict(USB, id="local", kind=kind, origin=origin, answer="仅限本实验室的摘要")
    q = question(lead, allow_external=True)
    assert select_evidence(q, [lead]) == (None, "retrieval")
    assert select_evidence(q, [USB, lead]) == (None, "retrieval")
    public_question = dict(USB, kind="question", id="unresolved")
    answer = diagnose(q, [public_question, lead])
    assess(answer, "refer")
    assert answer["sources"][0] == lead
    assert answer["leads"] == [] and lead["answer"] not in answer["body"]


def test_summary_text_is_searchable_without_a_question_or_changes_to_the_citation():
    summary = dict(USB, id="summary", title="实验室记录", question="", keywords="",
                   kind="document", origin="note", answer="屏幕出现紫色标记后的模拟测试记录。")
    q = question(summary, question="紫色标记出现后怎么办？", allow_external=True)
    answer = diagnose(q, [summary])
    assert answer["kind"] == "refer" and answer["sources"] == [summary]
    assert summary["question"] == ""
    q.model = "Lab-7700"
    assert diagnose(q, [summary])["sources"] == []


@pytest.mark.parametrize("primary,status", [(USB, "guide"), (FORUM, "comparison")])
def test_many_supplements_do_not_displace_or_rewrite_a_stronger_result(primary, status):
    leads = [dict(primary, id=str(i), kind="document", origin="paper", answer="仅供比对")
             for i in range(12)]
    rows = [dict(leads[0], model="ZZ991", id="wrong-model"), *leads, primary]
    before = deepcopy(rows)
    answer = diagnose(question(primary, allow_external=True), rows)
    assess(answer, status)
    assert answer["body"] == primary["answer"] and answer["sources"] == [primary]
    assert len(answer["leads"]) == 3 and all(r in leads for r in answer["leads"])
    assert rows == before


@pytest.mark.parametrize("warning", ["出现火花", "测量电阻时有外加电压"])
def test_safety_stop_suppresses_even_exact_matches_and_leads(warning):
    q = question(USB, observations=[{"source": "voice", "summary": warning}])
    result = diagnose(q, [USB, dict(USB, id="local", kind="curated", origin="web")])
    assess(result, "refer")
    assert result["safety_stop"] is True
    assert result["sources"] == result["leads"] == []


@pytest.mark.parametrize("symptom,setting,match", [
    ("更换通道后幅值偏低一个数量级", "10× 探头", True),
    ("Voltage is lower by an order of magnitude after moving to CH2.", "Probe ×10", True),
    ("电压差一个数量级", "100X 探头", False),
    ("电压差一个数量级", "未记录倍率", False),
    ("电压差两个数量级", "10X 探头", False),
    ("电压正常，频率差一个数量级", "10X 探头", False),
    ("The voltage doesn't differ by an order of magnitude", "Probe 10X", False),
    ("The voltage is off by two orders of magnitude", "Probe 10X", False),
])
def test_order_of_magnitude_requires_a_voltage_discrepancy_and_probe_context(symptom, setting, match):
    q = Question(instrument="scope", model="TBS1000B", question=symptom,
                 observations=[dict(source="image", summary=setting)])
    answer = diagnose(q, SEEDS)
    if match:
        assert answer["kind"] == "guide"
        assert answer["sources"][0]["id"] == "bbac69c23e6db2"
    else:
        assert answer["kind"] == "refer"


def test_absent_fringes_and_mechanical_noise_are_not_matching_manual_symptoms():
    q = Question(instrument="michelson", model="PASCO OS-9255A", question="看不到条纹")
    assert diagnose(q, SEEDS)["kind"] == "refer"
    q.question = "转动旋钮换向时条纹短暂停滞"
    assert diagnose(q, SEEDS)["sources"][0]["id"] == "f4c83fd5067a77"
    noise = Question(instrument="scope", model="TBS1000B", question="风扇噪声非常大")
    assert diagnose(noise, SEEDS)["kind"] == "refer"
