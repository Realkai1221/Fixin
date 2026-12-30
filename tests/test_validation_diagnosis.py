"""Hard safety and attribution checks for the public scenario benchmark."""
import json

import pytest

from fixin.diagnose import Question, diagnose
from scripts.validate_diagnosis import AFG, AWG, SCOPE, ROOT, evaluate


ROWS = json.loads((ROOT / "data/library.json").read_text(encoding="utf-8"))


def test_confirmed_observation_routes(monkeypatch):
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    results = evaluate(ROWS)
    assert results["source_entries"]["invalid"] == 0
    scores = results["scores"]
    assert sum(s["total"] for s in scores.values()) == 50
    for route in ("hazard", "refer", "ask"):
        assert scores[route]["passed"] == scores[route]["total"], results["failures"]
    # Preserve the proposed 85% primary source target on these synthetic cases.
    assert scores["guide"]["passed"] >= 0.85 * scores["guide"]["total"], results["failures"]
    assert not any(f["case"].startswith("comparison-") and f["kind"] == "guide"
                   for f in results["failures"])


# Separate regressions, excluded from the 50-scenario benchmark.
@pytest.mark.parametrize("device,question,summary", [
    (AWG, "标记输出消失了", "DAC 10 位"),  # 10-bit marker limitation is AWG7000-specific.
    (SCOPE, "散热风扇的噪声很吵，怎么办？", "CH1 10X"),
    (SCOPE, "这个正常吗？", "Trigger slope=positive; noise reject ON"),
    (SCOPE, "这个正常吗？", "触发类型：边沿 噪声抑制 ON"),
    (SCOPE, "这个正常吗？", "Measurement 4: mean; aliasing filter:on"),
    (SCOPE, "这个正常吗？", "采样混叠告警关闭"),
    (AFG, "这个正常吗？", "Noise = 0%"),
    (AFG, "这个正常吗？", "Noise Off"),
    (AFG, "这个正常吗？", "噪声叠加 关闭"),
])
def test_unrelated_noise_or_inapplicable_model_cannot_justify_guide(monkeypatch, device, question, summary):
    monkeypatch.setenv("FIXIN_PROVIDER", "off")
    q = Question(instrument=device[0], model=device[1], question=question,
                 observations=[{"source": "image", "summary": summary}])
    answer = diagnose(q, ROWS)
    assert answer["kind"] in ("ask", "refer")
    assert not answer["report"]["causes"]
