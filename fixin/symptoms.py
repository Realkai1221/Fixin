"""Matching hints only. Original units and observation summaries remain untouched."""
import re
from unicodedata import normalize

from .retrieval import _terms, compatible


# Recognize explicit peak-to-peak readings, including the reviewed CSV metric.
# A bare voltage, RMS, volts/div or a unitless statistic is not a Vpp measurement.
_PP = r"(?:p[ -]?p|peak[ -]to[ -]peak|峰峰值?)"
_VALUE = r"(?:\d{1,12}(?:\.\d{1,10})?|two|four|[两二四])"
_VOLT = r"(?:[muμ]?v(?:olts?)?|[毫微]?伏特?)"
_READING = re.compile(
    rf"(?P<label>峰峰值|vpp|peak[ -]to[ -]peak)?[ \t]{{0,5}}(?:[:=为是]|of)?[ \t]{{0,5}}"
    rf"(?<![a-z0-9.+−-])(?P<value>{_VALUE})[ \t]{{0,5}}(?P<unit>{_VOLT})(?:[ \t]{{0,5}}(?P<pp>{_PP}))?"
    r"(?![a-z0-9/])(?![ \t]*(?:/|per +div|rms|有效值|每格))", re.I,
)
_DIGITS = {"two": 2, "four": 4, "两": 2, "二": 2, "四": 4}


_SET = re.compile(r"(?:设定|设置|设为|预期|标称|expected|set)\s*(?:电压|幅度|amplitude|voltage)?\s*(?:为|是|to|is|[:=])?\s*$", re.I)
_MEASURED = re.compile(r"(?:实测|测得|显示|读数|measured|reads?|actual)\s*(?:电压|幅度|amplitude|voltage)?\s*(?:为|是|is|[:=])?\s*$", re.I)


def amplitude_double(text):
    """True for plausible doubling, None for contradictory stated readings."""
    text = normalize("NFKC", text)
    stated = re.search(r"翻倍|两倍|二倍|(?<![.\d])2\s*倍|加倍|大一倍|\b(?:twice|double[ds]?)\b", text, re.I)
    # Do not equate RMS and peak-to-peak. The CSV inspector independently
    # reports both statistics, so an RMS column label alone is not a conflict.
    if re.search(r"\d[ \t]*[mμu]?v[ \t]*(?:rms|有效值)|(?:设定|实测|输出)[ \t]*(?:有效值|RMS)", text, re.I):
        return None
    values = {}
    expected, measured = set(), set()
    for match in _READING.finditer(text):
        if not (match["label"] or match["pp"]):
            continue
        unit = match["unit"]
        if unit.startswith("M"):  # Never confuse mega- with milli-.
            continue
        scale = {"m": 1e-3, "毫": 1e-3, "u": 1e-6, "μ": 1e-6, "微": 1e-6}.get(unit[0], 1)
        raw = match["value"].lower()
        value = (_DIGITS.get(raw) or float(raw)) * scale
        values[value] = None  # A transcript and the display may repeat both values.
        prefix = text[max(0, match.start() - 32):match.start()]
        if _SET.search(prefix):
            expected.add(value)
        elif _MEASURED.search(prefix):
            measured.add(value)
    if len(expected) > 1 or len(measured) > 1 or expected & measured or len(values) > 2:
        return None
    if len(values) < 2:
        return bool(stated)
    first, second = values
    if first in measured or second in expected:
        first, second = second, first
    if first > 0 and 1.95 <= second / first <= 2.05:
        return True
    return None if stated else False


# The name of a measurement or a screen setting on its own isn't a symptom.
# These bilingual hints expand the search; the source still has to match.
_HINTS = (
    (r"(?:usb|flash drive|u\s*盘|优盘).{0,45}(?:fail|not|unrecognized|unknown|error|无法|不识别|失败|无反应|没反应|未识别|读不出)"
     r"|(?:not recogni[sz]|无法识别|不识别|未识别|读不出|找不到).{0,24}(?:usb|u\s*盘|优盘)", "无法识别 U 盘"),
    (r"ten times|factor of ten|十倍|倍率不符|\b10\s*times\b", "相差十倍"),
    (r"clipp(?:ed|ing)|截断|削顶", "削顶"),
    (r"overshoot|过冲|圆角", "过冲"),
    (r"aliasing|混叠", "混叠"),
    (r"frozen|不刷新|卡住|不触发", "不刷新"),
    (r"noisy|noise\b|毛刺|尖峰|噪声|噪音", "噪声"),
)
_COMMON = set("电压 电流 频率 显示 测量 读数 记录 没有 出现 结果 波形 信号 通道 输出 输入 设置 设定 采样 屏幕 错误 截图 "
              "voltage current frequency display waveform signal output measurement reading error channel screen".split())


_MAGNITUDE = re.compile(r"数量级|\borders? of magnitude\b", re.I)
_ONE_ORDER = re.compile(
    r"(?:相?差|偏[高低]|增大|降低|变[大小])(?:了|约|近|大约)?\s*[一1]\s*个?数量级|"
    r"\b(?:by (?:an|one) order of magnitude|(?:an|one) order of magnitude (?:higher|lower|off))\b", re.I,
)


def _tenfold_probe(text):
    """Only interpret an order-of-magnitude discrepancy with independent probe context."""
    text = normalize("NFKC", text)
    if not _ONE_ORDER.search(text) or len(_MAGNITUDE.findall(text)) != 1:
        return False
    if re.search(r"没有|并非|并未|不是|不到|不差|\b(?:not|never|less than|more than)\b|n't\b|"
                 r"频率|时间|电流|周期|相位|\b(?:frequency|time|current|period|phase)\b", text, re.I):
        return False
    return bool(re.search(r"电压|幅[值度]|\b(?:voltage|amplitude|vpp)\b", text, re.I)
                and re.search(r"探头|\bprobe\b", text, re.I)
                and re.search(r"(?<![.\d])10\s*[x×](?!\d)|[x×]\s*10(?![.\d])", text, re.I))


def search_text(q):
    # CSV labels like "noise density" occur on normal traces too. Use numerical
    # evidence for the condition checks, never as generic symptom keywords.
    typed = "\n".join([q.question, q.context] + [o.summary for o in q.observations if o.source == "voice"])
    media = "\n".join(o.summary for o in q.observations if o.source in {"image", "log"})
    # Only explicit symptom lines in media can supply a missing symptom. Plain
    # settings like "noise reject ON" or "aliasing filter OFF" cannot.
    symptom = (r"无法|失败|未识别|不识别|不刷新|无反应|没反应|读不出|不符|异常|增大|变小|降低|变少|减少|偏[低高]|翻倍|失真|"
               r"\b(?:fail(?:ed)?|unrecognized|not recognized|frozen|clipped|noisy)\b")
    issues = [line for line in media.splitlines() if re.search(symptom, line, re.I)]
    clues = "\n".join([typed, *issues])
    hints = [hint for pattern, hint in _HINTS if re.search(pattern, clues, re.I)]
    if q.instrument == "scope" and _ONE_ORDER.search(clues) and _tenfold_probe(typed + "\n" + media):
        hints.append("电压相差十倍")
    query = " ".join([typed, media, *hints])
    # Metadata (e.g. trigger auto or probe 10X) may refine ranking but must
    # not cause a manual procedure to be offered in response to a vague query.
    focus = " ".join([clues, *hints])
    return query, focus


def relevant(focus, row):
    """Require symptom overlap with the source, not just its solution or footnotes."""
    text = focus.strip().casefold()
    if re.search(r"风扇|异响|\bfan\b|rattling|audible", text):
        return False  # Mechanical noise and waveform noise are different faults.
    if any(key and key.casefold() in text for key in (row["title"], row["question"])):
        return True
    primary = " ".join(row.get(k, "") for k in ("title", "question", "keywords"))
    hits = _terms(focus).keys() & _terms(primary).keys() - _COMMON
    words = {term for term in hits if not term.startswith(":")}
    if len(words) >= 2:
        return True
    # A few distinctive single terms are enough in short requests.
    return bool(hits & {"削顶", "过冲", "混叠", "毛刺", "十倍", "噪声", "噪音", "触发", "零点",
                        "振铃", "补偿", "热电", "不刷", "截屏", "截图", "门控", "标记", "扫频",
                        "marker", "clipping", "screenshot", "overshoot", "aliasing"})


def applies(q, text, row):
    """Enforce prerequisites specific to the cited procedure."""
    if row["id"] == "bbac69c23e6db2" and _MAGNITUDE.search(text):
        return _tenfold_probe(text)
    if row["id"] == "f4c83fd5067a77":
        # Invisible fringes are different from a pause in their motion after reversal.
        return bool(re.search(r"换向|反向|反转|回差|空程|逆向|改变方向|backlash|revers|chang\w* direction", text, re.I))
    if row["id"] != "0ebda7066b9d86":
        return True
    # Marker disabling at ten bits is specific to AWG7000, even though the
    # catalogued manual covers AWG5000/7000 and the selector defaults to both.
    return (compatible(q.model, "AWG7000")
            and (not compatible(q.model, "AWG5000") or re.search(r"awg[- ]?7000", text, re.I))
            and not re.search(r"awg[- ]?5000|(?:dac|分辨率).{0,14}(?:8|12|14|16)\s*(?:位|bits?)", text, re.I))
