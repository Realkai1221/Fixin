"""Identity extraction must not invent a model from readings or mixed equipment."""
import pytest

from fixin.retrieval import compatible
from fixin.vision_identity import identify


@pytest.mark.parametrize("text,kind,model,brand", [
    ("泰克示波器ＴＢＳ１０００Ｂ-ＥＤＵ", "scope", "TBS1000B-EDU", "Tektronix"),
    ("Tektronix\nAWG 5000 / 7000", "awg", "AWG5000 / 7000", "Tektronix"),
    ("吉时利 DMM6500 数字万用表", "dmm", "DMM6500", "Keithley"),
    ("NI USB-4065 Multimeter", "dmm", "USB-4065", "NI"),
    ("TDS 1012 Oscilloscope", "scope", "TDS1012", None),
    ("AFG3000函数发生器", "awg", "AFG3000", None),
])
def test_identity(text, kind, model, brand):
    result = identify(text)
    assert result["instrument"] == kind
    assert result["model"] == model and compatible(result["model"], model)
    assert result["fields"] == ([{"label": "厂商", "value": brand}] if brand else [])
    assert not result["warnings"]


@pytest.mark.parametrize("text,kind", [
    ("I’m using a function generator at 1 kHz", "awg"),
    ("任意波形发生器", "awg"),
    ("数字存储示波器", "scope"),
    ("DMM 1000 mV", "dmm"),
    ("DMM 1000V", "dmm"),
    ("AWG 1000.1 Hz", "awg"),
    ("数字万用表USB读取失败", "dmm"),
    ("digital multi-meter", "dmm"),
    ("CH1 500 mV/div 2 ms/div 10X\nERROR 6500", None),
    ("TBS1OOOB DMM65OO Telescope", None),
])
def test_no_guessed_model(text, kind):
    result = identify(text)
    assert result.get("instrument") == kind
    assert "model" not in result


def test_conflicting_identities_prompt_manual_review():
    for text in ("AWG5000 connected to oscilloscope", "Tektronix and Keithley"):
        result = identify(text)
        assert result["warnings"] and "model" not in result and "instrument" not in result
    result = identify("TBS1000B / TDS 210")
    assert result["instrument"] == "scope" and "model" not in result and result["warnings"]
