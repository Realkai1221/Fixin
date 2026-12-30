"""Cross-format tests exercising the same inspection function as the UI."""
import json
import math

import pytest

from fixin.analysis_errors import InvalidInput
from fixin.science import inspect_data


def metrics(result):
    # Every value including decimated plot coordinates must be valid JSON.
    json.dumps(result, allow_nan=False)
    return {m["label"]: m["value"] for m in result["metrics"]}


@pytest.mark.parametrize("time", ["t_ms", "Time (ms)", "时间/毫秒", "t [ms]", "ms"])
def test_time_axis_and_manual_reselection(time):
    data = json.dumps({"id": list(range(32)), time: list(range(32)),
                       "A [mV]": [0, 2, 0, -2] * 8, "B": [1] * 32}).encode()
    result = inspect_data(data, ".json")
    assert result["chart"]["x"] == time and result["chart"]["y"] == "A [mV]"
    assert metrics(result)["主峰频率"] == "250 Hz"
    assert metrics(result)["峰峰值"] == "4 mV"
    result = inspect_data(data, ".json", "A [mV]", "B")
    assert "spectrum" not in result
    assert result["chart"]["points"][:2] == [[0, 1], [2, 1]]
    assert metrics(result)["均值"] == "1"


@pytest.mark.parametrize("x", ["t", "Time", "速度 (m/s)", "Voltage V/s", "m/s", "T [MS]"])
def test_no_fft_from_unsupported_time_unit(x):
    data = json.dumps({x: list(range(32)), "电流 (A)": [0, 1] * 16}).encode()
    assert "spectrum" not in inspect_data(data, ".json")


def test_reference_statistics_require_matching_units():
    data = "理论值 (V),实测 (V)\n0,1\n1,3\n2,5".encode()
    summary = metrics(inspect_data(data, ".csv"))
    assert summary["平均偏差"] == "2 V"
    assert summary["最大绝对偏差"] == "3 V"
    assert float(summary["均方根偏差"].split()[0]) == pytest.approx(math.sqrt(14/3))
    mismatch = data.replace(b" (V)", b" (mV)", 1)
    assert "平均偏差" not in metrics(inspect_data(mismatch, ".csv"))


def test_entire_data_used_despite_chart_limit():
    y = [0] * 10_000
    y[4085] = -1000
    y[4086] = 2000
    result = inspect_data(json.dumps(y).encode(), ".json")
    assert metrics(result)["均值"] == "0.1"
    assert metrics(result)["样本数"] == "10000"
    points = result["chart"]["points"]
    assert len(points) <= 1000
    assert points[0] == [1, 0] and points[-1] == [10_000, 0]
    assert [4086, -1000] in points and [4087, 2000] in points


def test_utf_bom_slash_units_and_jitter():
    data = "时间/s,电压/V\n" + "\n".join(f"{i**2},{i}" for i in range(25))
    result = inspect_data(data.encode("utf-8-sig"), ".csv")
    assert "spectrum" not in result
    assert metrics(result)["峰峰值"] == "24 V"
    assert any("等间隔" in w for w in result["warnings"])


def test_negative_first_sample_not_swallowed_as_header():
    result = inspect_data("−1\n2".encode(), ".csv")
    assert metrics(result)["峰峰值"] == "3"


@pytest.mark.parametrize("data", [
    b"0,1", b"x,y\n1,\n2,", b"t_s,CH1\n1,OL\n2,OL", b"x,y\n1,\n2,10",
    b"t,v\n0,3\n1,NaN", b"0,1\n1,-Inf", b"0,1\n1,1e-1000", b"0,1\n1,1e1000",
    b"0,1\n1,.5mV", b"1,1\n2," + b"9" * 4095 + b"x",
])
def test_no_silent_dropping_or_coercion(data):
    with pytest.raises(InvalidInput):
        inspect_data(data, ".csv")


@pytest.mark.parametrize("x,y", [("x", "x"), ("a", "y"), ("x", "a")])
def test_invalid_column_selection(x, y):
    with pytest.raises(InvalidInput):
        inspect_data(b"x,y\n1,2\n2,3", ".csv", x, y)


def test_txt_routing():
    log = b'ERROR -113,"Undefined header"\n'
    assert inspect_data(log, ".txt")["kind"] == "log"
    with pytest.raises(InvalidInput):
        inspect_data(log, ".log", "x", "y")
    table = inspect_data(b"time_ms\tError (V)\n1\t2\n2\t3", ".txt")
    assert table["kind"] == "series" and metrics(table)["均值"] == "2.5 V"


def test_english_time_and_chinese_voltage():
    data = json.dumps({"TIME (SECONDS)": list(range(32)), "电压（毫伏）": [0, 1] * 16}).encode()
    result = inspect_data(data, ".json")
    assert metrics(result)["主峰频率"] == "0.5 Hz"
    assert metrics(result)["峰峰值"] == "1 毫伏"
