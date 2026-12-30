"""Local frequency analysis of uniformly sampled real measurements."""
import numpy as np


SECONDS = {
    "s": 1., "sec": 1., "秒": 1.,
    "ms": 1e-3, "毫秒": 1e-3,
    "us": 1e-6, "µs": 1e-6, "μs": 1e-6, "微秒": 1e-6,
    "ns": 1e-9, "纳秒": 1e-9, "ps": 1e-12, "皮秒": 1e-12,
}


def spectrum(x: np.ndarray, y: np.ndarray, x_unit: str, y_unit: str) -> dict:
    """Return non-DC spectral bins and summaries for prevalidated finite columns."""
    metrics, methods, warnings = [], [], []
    result = {"metrics": metrics, "methods": methods, "warnings": warnings}
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    scale = SECONDS.get(x_unit)
    n = len(x)
    if not scale:
        warnings.append("未计算频谱。请使用带明确时间单位的横轴，例如 Time (ms)。")
        return result
    if n < 16:
        warnings.append("未计算频谱。至少需要 16 个等间隔采样点。")
        return result
    dt = (x[-1] - x[0]) / (n - 1)
    # Bound both local jitter and long-range phase drift from the uniform grid.
    if (dt <= 0 or np.max(np.abs(np.diff(x) - dt)) > 1e-4 * dt
            or np.max(np.abs((x - x[0]) - dt * np.arange(n))) > .01 * dt):
        warnings.append("时间须递增且等间隔。未插值或重排数据，已跳过频谱。")
        return result
    if np.ptp(y) == 0:
        warnings.append("读数恒定，没有可辨认的交流频率。")
        return result

    rate = 1 / (dt * scale)
    window = np.hanning(n + 1)[:-1]  # periodic Hann
    offset = y - y[0]
    magnitude = np.abs(np.fft.rfft((offset - offset.mean()) * window))
    amplitude = magnitude * (2 / window.sum())
    amplitude[0] = 0
    if n % 2 == 0:
        amplitude[-1] *= .5  # no negative-frequency counterpart at Nyquist
    peak = int(amplitude.argmax())
    if not peak:
        warnings.append("加窗后没有可辨认的交流频率。")
        return result
    if n % 2 == 0 and np.isclose(amplitude[-1], amplitude[peak], atol=0, rtol=1e-12):
        peak = len(amplitude) - 1  # Nyquist tone ties its nearest Hann side bin
    step = rate / n
    unit = y_unit or "原单位"

    def add(label, value, suffix):
        metrics.append({"label": label, "value": f"{value:.8g} {suffix}"})

    add("采样率", rate, "Hz")
    add("频率间隔", step, "Hz")
    add("主峰频率", peak * step, "Hz")
    add("主峰幅值（估算）", amplitude[peak], unit)
    methods.append("去均值后加周期 Hann 窗，计算单边 FFT。幅值按窗系数总和归一化，"
                   "省略直流，奈奎斯特频点不加倍。频率间隔为采样率除以样本数。")
    warnings.append("主峰仅是最大幅值频点，未必是基频。非整周期、混叠及频带边缘会影响读数。")
    if n >= 64:
        # For white Gaussian noise the interior periodogram is approximately
        # exponential. Remove the strongest line and nearby window leakage.
        bins = np.arange(1, (n + 1) // 2)
        background = magnitude[bins[np.abs(bins - peak) > 2]]
        psd = 2 * background**2 / (rate * (window @ window))
        density = np.sqrt(np.median(psd) / np.log(2))
        add("噪声密度（估算）", density, f"{unit}/√Hz")
        methods.append("噪声密度假设叠加高斯白噪声。剔除直流、奈奎斯特及主峰左右各两格（含主峰），"
                       "取单边功率谱密度中位数除以 ln 2 后开方。谱泄漏和杂散会影响估算，不能当作仪器底噪。")

    # Reduce only the displayed series. Keep the largest amplitude per band.
    display = np.arange(1, len(amplitude))
    if len(display) > 1000:
        display = [peak if b[0] <= peak <= b[-1] else int(b[amplitude[b].argmax()])
                   for b in np.array_split(display, 1000)]
        methods.append("频谱图分为 1000 个频段，每段仅绘制最大幅值点。指标由完整频谱计算。")
    result["spectrum"] = {"x": "频率 (Hz)", "y": f"幅值 ({unit})",
                          "points": [[float(i * step), float(amplitude[i])] for i in display]}
    return result
