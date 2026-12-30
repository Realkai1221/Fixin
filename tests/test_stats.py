"""Independent arithmetic checks for all-sample statistics."""
import math

import numpy as np
import pytest

from fixin.stats import statistics


def read(x, y):
    result = statistics(np.array(x), np.array(y), "ms", "mV")
    values = {m["label"]: m["value"] for m in result["metrics"]}
    return values, result["warnings"]


def test_line_with_offset_and_units():
    values, warnings = read([0, 1, 2, 3], [3, 1, -1, -3])
    assert not warnings
    assert values["均值"] == "0 mV"
    assert values["峰峰值"] == "6 mV"
    assert values["最小值"] == "-3 mV"
    assert values["最大值"] == "3 mV"
    assert values["拟合斜率"] == "-2 mV/ms"
    assert values["拟合截距"] == "3 mV"
    assert values["决定系数 R²"] == "1"
    for label, expected in [
        ("有效值 (RMS)", math.sqrt(5)),
        ("样本标准差", math.sqrt(20 / 3)),
        ("均值标准不确定度 (A 类，条件估计)", math.sqrt(20 / 3) / 2),
    ]:
        assert float(values[label].split()[0]) == pytest.approx(expected)


def test_outlier_is_not_removed():
    values, warnings = read(range(6), [1, 1, 1, 1, 1, 13])
    assert warnings
    assert values["离群候选"] == "1 个，样本序号 6"
    assert values["均值"] == "3 mV"
    assert float(values["有效值 (RMS)"].split()[0]) == pytest.approx(math.sqrt(29))


def test_degenerate_columns():
    values, warnings = read([1, 2, 3], [2, 2, 2])
    assert "决定系数 R²" not in values
    assert "离群候选" not in values
    assert values["拟合斜率"] == "0 mV/ms"
    assert values["拟合截距"] == "2 mV"
    assert values["样本标准差"] == "0 mV"
    assert values["有效值 (RMS)"] == "2 mV"
    assert warnings
    values, warnings = read([5, 5], [1, 2])
    assert "拟合斜率" not in values
    assert warnings


def test_large_offset_small_separation():
    values, warnings = read([1e16, 1e16 + 2], [0, 1])
    assert values["拟合斜率"] == "0.5 mV/ms"
    assert warnings


@pytest.mark.parametrize("x_scale, y_scale", [(1e-60, 1e60), (1e60, 1e-60)])
def test_extreme_scale(x_scale, y_scale):
    with np.errstate(all="raise"):
        values, _ = read([0, x_scale, -x_scale], [y_scale, y_scale, 0])
    assert float(values["决定系数 R²"]) == pytest.approx(0.75)
    assert float(values["拟合斜率"].split()[0]) == pytest.approx(0.5 * y_scale / x_scale, abs=0)


@pytest.mark.parametrize("x,y", [([], []), ([1], [2]), ([1, 2], [1, 2, 3])])
def test_requires_paired_readings(x, y):
    with pytest.raises(ValueError):
        read(x, y)
