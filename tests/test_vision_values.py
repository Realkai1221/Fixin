"""Field extraction tests use typed OCR strings, not an accuracy claim for pictures."""
from fixin.vision_values import measurements


def readings(text):
    return [(field["label"], field["value"]) for field in measurements(text)]


def test_screen_fields():
    assert readings("CH1 500 mV/div    Time 2 ms/div\nTrig: AUTO\nProbe 10X") == [
        ("电压刻度", "500 mV/div"), ("时基", "2 ms/div"),
        ("触发模式", "AUTO"), ("探头倍率", "10X"),
    ]
    assert readings("电流 5μA/格  时基 2 毫秒每格  触发模式：单次  ×10 探头") == [
        ("电流刻度", "5μA/格"), ("时基", "2 毫秒每格"),
        ("触发模式", "单次"), ("探头倍率", "×10"),
    ]


def test_generator_comparison_and_units():
    assert readings("1 kHz, set to 2 Vpp, measured amplitude: 4 Vpp at 1 MΩ") == [
        ("频率", "1 kHz"), ("设定峰峰值", "2 Vpp"), ("实测峰峰值", "4 Vpp"), ("阻抗", "1 MΩ"),
    ]
    assert readings("频率 1千赫兹，设定峰峰值为2伏，读数4伏峰峰值") == [
        ("频率", "1千赫兹"), ("设定峰峰值", "2伏"), ("实测峰峰值", "4伏峰峰值"),
    ]
    assert readings("Expected 2 volts peak-to-peak; Actual 4 V") == [
        ("设定峰峰值", "2 volts peak-to-peak"), ("实测电压", "4 V"),
    ]


def test_multimeter_and_errors_preserve_case_precision_and_sign():
    assert readings("−1.250e−3 VDC   +.42 mA   10 MΩ   10 mΩ   10 mΩ\n"
                    "Error -113, 错误代码：E-102, ERR#0xDF") == [
        ("电压", "−1.250e−3 VDC"), ("电流", "+.42 mA"),
        ("阻抗", "10 MΩ"), ("阻抗", "10 mΩ"),
        ("错误代码", "-113"), ("错误代码", "E-102"), ("错误代码", "0xDF"),
    ]


def test_skip_ambiguous_lines_values_and_suffixes():
    assert readings("DMM6500 CH2 2026.1.2 V; 2\nmV; 10 V/s; 5mVjunk; 1,5 V; 1 000 V") == []
    assert readings("Set 20 V\n2 V") == [("设定电压", "20 V"), ("电压", "2 V")]
    assert readings("Probe failed Auto 100x100") == []
    assert readings("–2.4 V  － 5 mA  —12 mV") == []


def test_bounded_fields_and_no_split_token():
    assert len(readings("\n".join(f"{i} V" for i in range(1000)))) == 24
    assert readings("1 V\n" + (" " * 16377) + "2 V/day") == [("电压", "1 V")]


def test_significant_unit_case_and_ocr_ambiguity():
    assert readings("Load 50 S  1 MS  2 Ms   50 Q   3 wV  50 Mv  3 MA  1 MS/div") == []
    assert readings("1 ms/div  2 mV  3 mA  10 MHz") == [
        ("时基", "1 ms/div"), ("电压", "2 mV"), ("电流", "3 mA"), ("频率", "10 MHz"),
    ]
    assert readings("发生器设为 2 Vpp，示波器却读到 4 Vpp") == [
        ("设定峰峰值", "2 Vpp"), ("实测峰峰值", "4 Vpp"),
    ]
