"""Identify explicit instrument readouts without changing magnitude, sign or SI prefix."""

import re

_NUMBER = r"(?:(?:[+−±-]|负|负数|minus|negative) *)?(?:\d{1,16}(?:\.\d{1,16})?|\.\d{1,16})(?:e[+−-]?\d{1,3})?"
# Keep SI symbols case sensitive even when matching English labels without case.
_VOLT = r"(?:(?-i:[pnuµμmkK]?)V|(?:micro|milli|kilo)?volts?|[纳微毫千]?伏(?:特)?)"
_UNITS = {
    "vpp": (rf"{_VOLT} *(?:p[- ]?p|pk[- ]?pk|peak[- ]to[- ]peak|峰峰值)", "峰峰值"),
    "volt": (rf"{_VOLT}(?: *(?:rms|ac|dc|有效值))?", "电压"),
    "amp": (r"(?:(?-i:[pnuµμmkK]?A)|[纳微毫千]?安(?:培)?)", "电流"),
    "time": (r"(?:(?-i:[pnuµμm]?s)|[皮纳微毫]?秒)", "时间"),
    "freq": (r"(?:(?-i:[mMkKgG]?)Hz|(?:kilo|mega|giga)?hertz|[毫千兆吉]?赫(?:兹)?)", "频率"),
    "ohm": (r"(?:(?-i:[mMkKgG]?) *(?:Ω|Ω|ohms?)|[毫千兆]?欧(?:姆)?)", "阻抗"),
}
_SCALE = {"volt": "电压刻度", "amp": "电流刻度", "time": "时基"}
_UNIT = "|".join(f"(?P<{key}>{pattern})" for key, (pattern, _) in _UNITS.items())
_READING = re.compile(
    rf"(?<![a-z0-9_.+−±–—－＋-])(?<!\d[,，])(?<![−±+–—－＋-] )(?P<reading>{_NUMBER} *(?:{_UNIT})"
    r"(?P<scale> *(?:[/／] *(?:div(?:ision)?|格)|per +division|每格))?)"
    r"(?![a-z0-9_])(?! *[/／])", re.I,
)
_TRIGGER = re.compile(
    r"(?:\btrig(?:ger)?\.? *(?:mode)?|触发(?:模式)?) *[:：=]? *"
    r"(?P<trigger>auto|normal|single|自动|正常|普通|单次)(?![a-z])", re.I,
)
_RATIO = r"(\d{1,4} *(?:[x×倍]|:1)|[x×] *\d{1,4})"
_PROBE = re.compile(
    r"(?:\bprobe(?: +(?:ratio|attenuation))?|探头(?:倍率|衰减)?) *[:：=]? *"
    + _RATIO + r"(?![a-z0-9])", re.I,
)
_PROBE_AFTER = re.compile(r"(?<![a-z0-9.])" + _RATIO + r" *(?:probe\b|探头)", re.I)
_ERROR = re.compile(
    r"(?:\berr(?:or)?(?: *code)?|错误(?:代码|码)?|报错|故障码) *[:：=#]? *"
    r"(?P<code>[+−-]?(?:0x[0-9a-f]{1,12}|[a-z]{0,4}-?\d{1,10}[a-z]?))(?![a-z0-9_.-])", re.I,
)
_ROLE = re.compile(
    r"(?:(?P<set>设定|设置|设为|调到|预期|期望|\bset|\bexpected)|"
    r"实测值?|测得|测量|实际|显示|读数|读到|\bshowing|\bmeasured|\bactual|\breads?)"
    r" *(?:电压|幅度|峰峰值|amplitude|voltage|vpp)? *(?:为|是|到|to|is)? *[:：=]? *$", re.I,
)


def measurements(text: str) -> list[dict[str, str]]:
    """Keep distinct values in source order, with no interpolation across OCR lines."""
    if len(text) > 16384:
        text = text[:16384].rpartition("\n")[0]
    text = re.sub(r"[^\S\n\r]+", " ", text)
    found = []
    for pattern, label in ((_TRIGGER, "触发模式"), (_ERROR, "错误代码"),
                           (_PROBE, "探头倍率"), (_PROBE_AFTER, "探头倍率")):
        for match in pattern.finditer(text):
            found.append((match.start(), label, match[1]))
    for match in _READING.finditer(text):
        key = next(k for k in _UNITS if match[k])
        if match["scale"] and key not in _SCALE:
            continue
        label = _SCALE[key] if match["scale"] else _UNITS[key][1]
        prefix = text[max(0, match.start() - 48):match.start()]
        if re.search(r"(?:^|[^a-z0-9])\d+ $", prefix, re.I):
            continue  # e.g. thousands grouped with spaces; never return just the last group
        if key == "volt" and not match["scale"] and re.search(r"(?:峰峰值|Vpp) *[:：=为]? *$", prefix, re.I):
            label = "峰峰值"
        if role := _ROLE.search(prefix):
            label = ("设定" if role["set"] else "实测") + label
        found.append((match.start(), label, match["reading"]))
    distinct = dict.fromkeys((label, value) for _, label, value in sorted(found))
    return [{"label": label, "value": value} for label, value in list(distinct)[:24]]
