"""Reproducible local analysis of the user's chosen columns, never instrument control."""
import math
import re

import numpy as np

from .analysis_errors import InvalidInput
from .spectrum import SECONDS, spectrum
from .stats import statistics
from .table import MAX_BYTES, decode_text, parse_table


# Require units on a header, not a guessed time scale based on data spacing.
_BRACKETED = re.compile(r"[(（\[【]\s*([\wµΩ°%]+)\s*[】\]）)]$")
_SI = re.compile(r"[fpnuμµmkMGT]?(?:[VAWTFHJCm]|Ω|Ohm|Hz|Pa|rad)|K|°C|%"
                 r"|[皮纳微毫千兆]?(?:伏特?|安培?|欧姆|赫兹)")
_REFERENCE = re.compile(r"^(?:理论|参考|标称|预期|(?:reference|expected|theoretical|nominal|ref)(?![a-z]))", re.I)
_NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


def _unit(header):
    match = _BRACKETED.search(header)
    if match:
        suffix = match[1]
    elif "/" in header:
        # Distinguish "时间/s" from compound units such as "speed (m/s)".
        prefix, _, suffix = header.partition("/")
        if _SI.fullmatch(re.split(r"[\s_]+", prefix.strip())[-1]):
            return ""
        suffix = suffix.strip()
    else:
        suffix = re.split(r"[\s_]+", header)[-1]
    if suffix.casefold() in ("second", "seconds", "sec"):
        return "s"
    return suffix if suffix in SECONDS or _SI.fullmatch(suffix) else ""


def _number(cell):
    if cell is None:
        return None
    value = str(cell).strip().replace("−", "-")
    if not _NUMBER.fullmatch(value):
        if value.lower().lstrip("+-") in ("nan", "inf", "infinity"):
            raise InvalidInput("数据含非有限值，请核对原始读数。")
        return None
    # Keep derived quantities in the supported range, including after squaring.
    n = float(value)
    if n == 0 and not re.search("[1-9]", value.lower().split("e")[0]):
        return 0.
    if not 1e-60 <= abs(n) <= 1e60:
        raise InvalidInput("非零读数的绝对值需在 1e−60 至 1e60 之间，请检查单位和指数。")
    return n


def _axes(headers, rows, x, y, warnings):
    cols = {}
    if len(rows) < 2:
        raise InvalidInput("数据分析至少需要两行读数。")
    for i, header in enumerate(headers):
        values = [_number(row[i]) for row in rows]
        if all(v is None for v in values):
            if not any((r[i] or "").strip() for r in rows):
                raise InvalidInput("发现空数据列，请检查缺失值。")
            continue
        if None in values:
            raise InvalidInput("数值列含缺失值或非数字，请将单位写在表头并检查每行。")
        cols[header] = np.array(values)
    if not cols:
        raise InvalidInput("找不到完整数值列。请使用小数点或科学计数法，单位写在表头。")
    if len(cols) < len(headers):
        warnings.append("已忽略纯文本列。")
    if len(cols) == 1:
        if len(headers) > 1 and _unit(next(iter(cols))) in SECONDS:
            raise InvalidInput("只有时间列包含数字，请检查测量列的量程、读数和单位。")
        name = "样本序号"
        while name in headers:
            name += "*"
        cols = {name: np.arange(1., len(rows)+1), **cols}
        warnings.append("只有一个数值列，已补充从 1 开始的样本序号。")
    if (x and x not in cols) or (y and y not in cols) or (x and x == y):
        raise InvalidInput("请为横轴和纵轴选择两个不同的有效数值列。")
    if not x:
        candidates = [h for h in cols if h != y]
        x = next((h for h in candidates if _unit(h) in SECONDS), candidates[0])
    if not y:
        candidates = [h for h in cols if h != x]
        y = next((h for h in candidates if h.lower() not in ("index", "id", "序号")), candidates[0])
    if len(cols) > 2:
        warnings.append("文件含多个数值列，请确认当前选择的横轴和纵轴。")
    return list(cols), x, y, cols[x], cols[y]


def _points(x, y, methods):
    if len(x) <= 1000:
        return np.column_stack((x, y)).tolist()
    # Keep the endpoints and Y extrema in acquisition order, not interpolated values.
    ids = [0]
    for part in np.array_split(np.arange(1, len(x)-1), 499):
        ids.extend(sorted({part[y[part].argmin()], part[y[part].argmax()]}))
    ids.append(len(x)-1)
    methods.append("图中保留首尾样本及中间 499 段各自的 Y 极值，计算使用全部样本。")
    return np.column_stack((x[ids], y[ids])).tolist()


def _compare(result, x, y, xu, yu):
    if not xu or xu != yu:
        result["warnings"].append("对照列与测量列需标注相同单位，未计算偏差。")
        return
    delta = y - x
    for label, value in (("平均偏差", math.fsum(delta) / len(y)),
                         ("均方根偏差", math.sqrt(float(np.mean(delta**2)))),
                         ("最大绝对偏差", np.max(np.abs(delta)))):
        result["metrics"].append({"label": label, "value": f"{value:.8g} {yu}"})
    result["methods"].append("根据表头将 X 视为参考值，逐行计算 Y−X。请核对两列是否为同一量的配对数据。")


def inspect_data(data: bytes, suffix: str, x: str = "", y: str = "") -> dict:
    """Analyze one complete local file. Do not drop, fill, sort or resample rows."""
    if not data or len(data) > MAX_BYTES:
        raise InvalidInput("请提供不超过 5 MiB 的非空文件。")
    if suffix in (".txt", ".log"):
        from .logs import inspect_log, looks_like_log
        text = decode_text(data)
        if suffix == ".log" or looks_like_log(text):
            if x or y:
                raise InvalidInput("日志不能选择坐标轴。")
            return inspect_log(text)

    headers, rows, warnings = parse_table(data, suffix)
    columns, x, y, xs, ys = _axes(headers, rows, x, y, warnings)
    xu, yu = _unit(x), _unit(y)
    if not yu:
        warnings.append("未识别纵轴单位，按原列数值计算。请核对表头和量程。")
    result = {
        "kind": "series", "text": "", "columns": columns, "warnings": warnings,
        "fields": [{"label": "横轴", "value": x}, {"label": "纵轴", "value": y}],
        "metrics": [{"label": "样本数", "value": str(len(rows))}],
        "methods": ["按文件顺序计算，未删除样本或插值。统计与拟合保留表头单位。"],
    }
    if _REFERENCE.match(x):
        _compare(result, xs, ys, xu, yu)
    for part in (statistics(xs, ys, xu, yu), spectrum(xs, ys, xu, yu)):
        for key in ("metrics", "methods", "warnings"):
            result[key].extend(part[key])
        if "spectrum" in part:
            result["spectrum"] = part["spectrum"]
    if xu in SECONDS:
        warnings.append("A 类均值不确定度仅适用于独立且稳定的重复读数，不适合直接解释波形。")
    result["chart"] = {"x": x, "y": y, "points": _points(xs, ys, result["methods"])}
    return result
