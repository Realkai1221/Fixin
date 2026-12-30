"""Risk and explicit disagreement checks run independently of model availability."""
from types import SimpleNamespace

import pytest

from fixin.diagnostic_guard import conflict, hazard


@pytest.mark.parametrize("text", [
    "Error HIGH_VOLTAGE", "火花", "The probe is smoking", "Short-circuit fault",
    "联锁", "实验中有焦味", "电弧", "overheating", "remove the cover", "Ｅｌｅｃｔｒｉｃ ｓｈｏｃｋ"
])
def test_hazard(text):
    assert hazard(text)


def review(*summaries, model="Tektronix AWG5000 / 7000", instrument="awg", load="high"):
    return conflict(SimpleNamespace(
        instrument=instrument, model=model, question="2 Vpp 实测 4 Vpp", context="",
        setup="yes", load=load, observations=[SimpleNamespace(summary=s) for s in summaries],
    ))


def test_generator_calibration_and_actual_load_are_distinct():
    conditions = "AWG7000 负载设为 50 Ω，示波器 TBS1000B 输入阻抗 1 MΩ"
    assert not hazard(conditions)
    assert not review(conditions)
    assert review(conditions, "已接 50 Ω 终端")
    assert review("Scope input: 50 ohms")
    assert review("实际负载：５０ Ω")
    assert review("输出为方波")
    assert review("Generator load: High-Z")
    assert review("实际负载 1 MΩ", load="matched")
    assert not review(conditions, "已接 50 Ω 终端", load="matched")


def test_same_instrument_only():
    assert review("型号 AFG3000")
    assert review("TBS2000", model="TBS1000B", instrument="scope")
    assert not review("AWG5000", model="TBS1000B", instrument="scope")
    assert review("型号 DMM7510", model="DMM6500", instrument="dmm")
    assert not review("型号 TBS1000B-EDU", model="TBS1000B", instrument="scope")


@pytest.mark.parametrize("text", [
    "安全风险", "Chassis hot", "smell of melting plastic", "2.5 kV", "3 kilovolts",
    "输入为 1 千伏", "230V AC", "input -110.0 VAC", "220 伏", "200Vpp",
])
def test_escalation_cues(text):
    assert hazard(text)


@pytest.mark.parametrize("text", [
    "500 mV/div", "1.200 V", "900 mVpp", "5.330 volts", "CH1 500μV", "2.5 Vpp",
])
def test_subunit_and_fractional_readings(text):
    assert not hazard(text)


def test_positive_supply_cues_in_resistance_checks():
    from fixin.diagnostic_guard import energized_resistance
    for reading in ["被测电阻外加电压 12 V", "电阻上仍有 12 V", "电阻两端有电压",
                    "resistance of an energized circuit", "resistor, load powered"]:
        assert energized_resistance(reading)
    for reading in ["四线法，电阻无外加电压", "电阻未外接电压", "电阻 12 Ω", "电阻仍有 12 Ω",
                    "resistance of a de-energized circuit", "resistor, load powered off",
                    "resistance, no external voltage", "voltage, load powered"]:
        assert not energized_resistance(reading)


def test_spoken_terminations():
    assert review("scope input set to fifty ohms")
    assert review("示波器输入阻抗为五十欧姆")
    assert review("external 50-ohm terminator")
    assert not review("发生器按五十欧姆负载标称，示波器输入阻抗为 1 MΩ")


def test_high_impedance_requires_consistent_receiver_units():
    for other in ["示波器输入端 50 Ω", "终端为 50Ω", "Scope input 75 ohm",
                  "Scope input 1 mΩ", "实际负载不是高阻"]:
        assert review(other)
    for same in ["Scope input 1 MΩ", "输入阻抗 1000 kΩ", "实际负载 1 兆欧"]:
        assert not review(same)
