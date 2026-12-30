"""Descriptive statistics of all paired samples, in the supplied display units."""
from math import fsum, sqrt

import numpy as np

from .analysis_errors import InvalidInput


def _center(values):
    # The mean itself can round to one endpoint on a large DC offset.
    # Center again on the small residual to retain the spread in that case.
    mean = fsum(values) / len(values)
    residual = values - mean
    residual -= residual.mean()
    return mean, residual, float(np.sum(residual * residual))


def statistics(x: np.ndarray, y: np.ndarray, x_unit: str, y_unit: str) -> dict:
    """Use the finite, magnitude-bounded pairs validated by the data importer."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    if x.ndim != 1 or x.shape != y.shape or len(y) < 2:
        raise InvalidInput("统计分析至少需要两组配对读数。")
    n = len(y)
    metrics, methods, warnings = [], [], []

    def add(label, number, unit=y_unit):
        value = format(number, ".8g") if number else "0"
        metrics.append({"label": label, "value": f"{value} {unit}".rstrip()})

    mean, dy, syy = _center(y)
    stdev = sqrt(syy / (n - 1))
    add("均值", mean)
    add("有效值 (RMS)", sqrt(float(np.mean(y * y))))
    low, high = y.min(), y.max()
    add("峰峰值", high - low)
    add("最小值", low)
    add("最大值", high)
    add("样本标准差", stdev)
    add("均值标准不确定度 (A 类，条件估计)", stdev / sqrt(n))
    methods.extend([
        "Y 按样本等权。有效值包含直流分量，峰峰值取样本极差，样本标准差 s 使用 n−1 作分母。",
        "仅当各点为同一量的独立、稳定重复测量时，s/√n 才估计均值的 A 类标准不确定度。"
        "波形或漂移序列不宜这样解释，未计入校准等其他来源。",
    ])

    if n >= 4:
        q1, q3 = np.quantile(y, [0.25, 0.75], method="linear")
        margin = 1.5 * (q3 - q1)
        ids = np.flatnonzero((y < q1 - margin) | (y > q3 + margin)) + 1
        detail = "，样本序号 " + "、".join(map(str, ids[:5])) if len(ids) else ""
        metrics.append({"label": "离群候选", "value": f"{len(ids)} 个{detail}" + ("…" if len(ids) > 5 else "")})
        methods.append("Y 的线性插值四分位数区间两端各延伸 1.5 倍四分位距。"
                       "仅标记区间外样本，序号从 1 开始，全部保留。")
        if len(ids):
            warnings.append("请核对离群候选与正常波形、瞬态和量程的关系，不能仅凭标记判定故障。")
    else:
        warnings.append("少于 4 个样本，未筛查离群点。")

    _, dx, sxx = _center(x)
    if not sxx:
        warnings.append("X 无变化，无法估计斜率，已跳过线性拟合。")
    else:
        sxy = float(np.sum(dx * dy))
        slope = sxy / sxx
        unit = f"{y_unit}/{x_unit}" if x_unit and y_unit else ""
        add("拟合斜率", slope, unit)
        add("拟合截距", fsum(y - slope * x) / n)
        if syy:
            add("决定系数 R²", min(1.0, (sxy / sqrt(sxx) / sqrt(syy)) ** 2), "")
        else:
            warnings.append("Y 无变化，决定系数 R² 无定义。")
        methods.append("按原列数值做含截距的等权最小二乘拟合 Y = aX + b。"
                       "R² 仅描述样本的线性关系，不验证物理模型或因果。")
        if n == 2:
            warnings.append("两点即可确定直线，无法检验线性。")

    return {"metrics": metrics, "methods": methods, "warnings": warnings}
