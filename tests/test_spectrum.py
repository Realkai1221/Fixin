"""Synthetic records with known sampling, tones and noise density."""
import json

import numpy as np
import pytest

from fixin.spectrum import spectrum


def values(result):
    return {m["label"]: float(m["value"].split()[0]) for m in result["metrics"]}


@pytest.mark.parametrize("unit,scale", [("ms", 1e3), ("秒", 1), ("us", 1e6), ("µs", 1e6), ("μs", 1e6)])
@pytest.mark.parametrize("n", [63, 64, 8192])
def test_tone_offset_units_and_peak_preservation(n, unit, scale):
    seconds = np.arange(n) / 8000
    frequency = 8000 * 17 / n
    y = 123.45 + 2.5 * np.sin(2 * np.pi * frequency * seconds)
    result = spectrum(seconds * scale, y, unit, "mV")
    metrics = values(result)
    assert metrics["采样率"] == pytest.approx(8000)
    assert metrics["频率间隔"] == pytest.approx(8000 / n)
    assert metrics["主峰频率"] == pytest.approx(frequency)
    assert metrics["主峰幅值（估算）"] == pytest.approx(2.5)
    assert ("噪声密度（估算）" in metrics) == (n >= 64)
    chart = result["spectrum"]
    assert "mV" in chart["y"] and "Hz" in chart["x"]
    points = chart["points"]
    assert len(points) == min(n // 2, 1000)
    assert all(0 < a[0] < b[0] for a, b in zip(points, points[1:]))
    assert max(points, key=lambda p: p[1]) == pytest.approx([frequency, 2.5])
    json.dumps(result, allow_nan=False)


def test_nyquist_not_doubled():
    i = np.arange(64, dtype=float)
    m = values(spectrum(i, 3 * (-1.)**i, "ms", "V"))
    assert m["主峰频率"] == pytest.approx(500)
    assert m["主峰幅值（估算）"] == pytest.approx(3)


def test_white_noise_proxy():
    rate = 8192
    t = np.arange(4 * rate) / rate
    y = np.random.default_rng(37).normal(scale=.4, size=len(t)) + 8 * np.sin(2*np.pi*16*t)
    result = spectrum(t, y, "s", "V")
    assert values(result)["噪声密度（估算）"] == pytest.approx(.4 * np.sqrt(2/rate), rel=.05)


@pytest.mark.parametrize("x,unit", [
    (np.arange(100.), ""), (np.arange(100.), "Ms"), (np.arange(100.), "mV"),
    (np.arange(15.), "s"), (-np.arange(32.), "s"), (np.zeros(32), "s"),
    (np.r_[0., np.arange(31.)], "s"), (np.r_[np.arange(16.), 16.01], "s"),
    (np.arange(2000.) + .02 * np.sin(np.arange(2000.) * np.pi / 1000), "ms"),
])
def test_invalid_sampling_has_no_spectrum(x, unit):
    result = spectrum(x, np.arange(len(x), dtype=float), unit, "A")
    assert result["warnings"] and not result["metrics"] and "spectrum" not in result


def test_constant_signal_has_no_peak():
    result = spectrum(np.arange(32.), np.full(32, 1.234), "ns", "")
    assert result["warnings"] and not result["metrics"] and "spectrum" not in result
