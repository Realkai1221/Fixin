"""Exercise confirmed observations against the public catalog without a model or a database."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fixin import models
from fixin.diagnose import Question, diagnose

ROWS = json.loads((Path(__file__).parents[1] / "data/library.json").read_text(encoding="utf-8"))
REPORT_KEYS = {"observations", "causes", "missing", "checks", "verification", "warnings"}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setenv("FIXIN_PROVIDER", "off")


def awg(observations, **kwargs):
    return Question(instrument="awg", model="AWG5000", question="为什么？",
                    observations=observations, **kwargs)


@pytest.mark.parametrize("observations", [
    [{"source": "image", "summary": "屏幕"}] * 7,
    [{"source": "log", "summary": "x" * 901}],
    [{"source": "voice", "summary": "  \n"}],
    [{"source": "manual", "summary": "This is a verified manual."}],
    [{"source": "image", "summary": "屏幕", "raw": "unexpected"}],
])
def test_observation_constraints(observations):
    with pytest.raises(ValidationError):
        awg(observations)


@pytest.mark.parametrize("observations", [
    [{"source": "voice", "summary":
      "I set two volts peak-to-peak, and the scope reads four volts peak-to-peak."}],
    [{"source": "image", "summary": "发生器设定 2 Vpp"},
     {"source": "series", "summary": "示波器实测 4 Vpp"}],
])
def test_readings_survive_clarification_and_only_matching_setup_gets_faq(observations):
    q = awg(observations)
    assert diagnose(q, ROWS)["prompt"]["key"] == "setup"
    q.setup = "yes"
    assert diagnose(q, ROWS)["prompt"]["key"] == "load"
    q.load = "matched"
    assert diagnose(q, ROWS)["kind"] == "refer"
    q.load = "high"
    result = diagnose(q, ROWS)
    faq = next(row for row in ROWS if row["id"] == "d40ec71719c88f")
    assert result["kind"] == "guide"
    assert result["sources"][0] == faq
    assert result["body"] == faq["answer"]
    report = result["report"]
    assert set(report) == REPORT_KEYS
    for lines in report.values():
        assert isinstance(lines, list) and all(isinstance(line, str) for line in lines)
    for obs in observations:
        assert obs["summary"] in "\n".join(report["observations"])
    assert report["verification"]


@pytest.mark.parametrize("unit", ["µVpp", "uVpp"])
def test_convert_units_for_comparison_only(unit):
    summary = f"1 mVpp, 2000 {unit}"
    result = diagnose(awg([{"source": "series", "summary": summary}]), ROWS)
    assert result["prompt"]["key"] == "setup"
    assert summary in result["report"]["observations"][0]


@pytest.mark.parametrize("readings", [
    "2 Vrms 实测 4 Vpp", "2 Vpp 实测 4 mVpp", "2 Vpp, 4 Vpp/div", "2 Vpp, 4 Vpp per division",
])
def test_incompatible_units_do_not_trigger_doubling(readings):
    result = diagnose(awg([{"source": "image", "summary": readings}]), ROWS)
    assert result["kind"] == "refer"


def test_missing_faq_does_not_substitute_another_source():
    q = awg([{"source": "image", "summary": "2 Vpp 实测 4 Vpp"}], setup="yes", load="high")
    remaining = [row for row in ROWS if row["id"] != "d40ec71719c88f"]
    result = diagnose(q, remaining)
    assert result["kind"] == "refer"
    assert not result["sources"] and not result["report"]["causes"]


def test_private_log_guides_retrieval_even_if_external_provider_is_enabled(monkeypatch):
    monkeypatch.setattr(models, "info", lambda: {"available": True, "external": True})
    monkeypatch.setattr(models, "respond", lambda *a, **kw: pytest.fail("external call"))
    q = Question(instrument="dmm", model="DMM6500", question="请帮忙排查",
                 allow_external=True, observations=[
                     {"source": "log", "summary": "万用表无法识别 U 盘"},
                 ])
    result = diagnose(q, ROWS)
    assert result["kind"] == "guide"
    assert result["sources"][0]["id"] == "a8116d853cd547"
    assert result["body"] == result["sources"][0]["answer"]


@pytest.mark.parametrize("model, summary", [
    ("TBS1000B", "TBS1000B · CH1 500 mV/div · 1 ms/div"),
    ("Unknown999", "换成 10X 探头后，为什么电压读数相差十倍？"),
])
def test_screen_settings_or_unrelated_model_cannot_justify_a_diagnosis(model, summary):
    q = Question(instrument="scope", model=model, question="怎么回事？",
                 observations=[{"source": "image", "summary": summary}])
    result = diagnose(q, ROWS)
    assert result["kind"] == "refer"
    assert not result["report"]["causes"]


@pytest.mark.parametrize("danger", ["外壳冒烟", "sparks from the panel"])
def test_hazard_in_final_observation_overrides_confirmed_setup(danger):
    observations = [{"source": "series", "summary": "设定 2 Vpp，实测 4 Vpp"}]
    observations += [{"source": "image", "summary": "X" * 900}] * 4
    observations.append({"source": "voice", "summary": "Y" * 820 + " " + danger})
    result = diagnose(awg(observations, setup="yes", load="high"), ROWS)
    assert result["kind"] == "refer"
    assert not result["sources"]
    assert not result["report"]["causes"]
    assert not result["report"]["checks"]
    assert not result["report"]["verification"]


@pytest.mark.parametrize("summary", [
    "输出为 2 V RMS（有效值），测到 4 Vpp",
    "实测电压 2 Vpp，设定电压 4 Vpp",
    "设定 2 Vpp，实测 3 Vpp",
    "实测 4 Vpp，实测 2 Vpp",
])
def test_conflicting_amplitudes_override_confirmation(summary):
    q = awg([{"source": "image", "summary": summary}], setup="yes", load="high")
    q.question = "峰峰值翻倍"
    result = diagnose(q, ROWS)
    assert result["kind"] == "refer"
    assert not result["report"]["causes"]


@pytest.mark.parametrize("question", [
    "发生器设为 2 Vpp，示波器却读到 4 Vpp，为什么？",
    "发生器设为 2 Vpp，为什么读数不对？",
])
def test_full_waveform_review_uses_peak_to_peak_only(question):
    from fixin.science import inspect_data

    sample = Path(__file__).parents[1] / "examples/waveform.csv"
    data = inspect_data(sample.read_bytes(), ".csv")
    # Mirror static/review.js. In particular, do not interpret the adjacent
    # mean and RMS lines as one reading with a different voltage unit.
    fields = data["fields"] + data["metrics"]
    summary = "合成示例\n" + "\n".join(f"{item['label']} = {item['value']}" for item in fields)
    q = Question(instrument="awg", model="Tektronix AWG5000 / 7000", question=question,
                 observations=[{"source": "series", "summary": summary}])
    assert diagnose(q, ROWS)["prompt"]["key"] == "setup"
    q.setup = "yes"
    assert diagnose(q, ROWS)["prompt"]["key"] == "load"
    q.load = "high"
    result = diagnose(q, ROWS)
    assert result["kind"] == "guide"
    assert result["sources"][0]["id"] == "d40ec71719c88f"
    assert summary in result["report"]["observations"][0]
    assert any("合成" in text for text in result["report"]["warnings"])
    q.load = "matched"
    assert diagnose(q, ROWS)["kind"] == "refer"


@pytest.mark.parametrize("summary", ["被测电阻外加电压 12 V", "电阻上仍有 12 V", "安全提示 = 安全风险"])
def test_external_voltage_blocks_resistance_procedures(summary):
    q = Question(instrument="dmm", model="DMM6500", question="测低阻时表笔会影响读数吗？",
                 observations=[{"source": "image", "summary": summary}])
    result = diagnose(q, ROWS)
    assert result["kind"] == "refer"
    assert not result["sources"]
    assert not result["report"]["checks"]
