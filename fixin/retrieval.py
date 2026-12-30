"""Small-corpus search. Model compatibility is a filter, not evidence of a fix."""

from collections import Counter
from functools import lru_cache
from math import log1p
import re
import unicodedata


def _normalize(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").lower().strip()


# A slash often abbreviates a shared prefix, e.g. AWG5000/7000 or 34460A/61A.
_MODEL = re.compile(
    r"(?<![a-z0-9])([a-z]{1,8}[- ]?)?(\d{3,}[a-z0-9]*|\d{2}[a-z][a-z0-9]*)"
    r"((?:\s*/\s*\d+[a-z0-9]*)*)(?![a-z0-9])"
)
_UNSPECIFIED = {"", "unknown", "n/a", "none", "unspecified", "未知", "不详", "未指定", "未填写", "不确定", "通用"}


def _models(text: str) -> set[str]:
    text = _normalize(text)
    codes = set()
    for match in _MODEL.finditer(text):
        prefix, number, suffixes = match.groups()
        prefix = (prefix or "").rstrip("- ")
        if prefix in {"agilent", "rigol", "keysight", "keithley", "model", "fluke", "pasco", "tti"}:
            prefix = ""
        unit = re.sub(r"^\d+", "", number) + text[match.end():].lstrip()
        if not prefix and re.match(r"(?:[kmg]?hz|[muμ]v|[mk]?ω|nm|mm)(?![a-z])", unit):
            continue
        codes.add(prefix + number)
        for suffix in suffixes.split("/")[1:]:
            code = suffix.strip()
            codes.add(prefix + number[:max(0, len(number) - len(code))] + code)
    return codes


def compatible(model: str, candidate_model: str) -> bool:
    """Require an actual shared model code or the same explicit full model name."""
    name = _normalize(model)
    if name in _UNSPECIFIED or _normalize(candidate_model) in _UNSPECIFIED:
        return False
    return name == _normalize(candidate_model) or bool(_models(name) & _models(candidate_model))


_ALIASES = {
    "amplitude": r"幅值|幅度|峰峰值|\bamplitude\b|vpp|peak.to.peak",
    "double": r"翻倍|两倍|加倍|二倍|2\s*倍|大一倍|\b(?:twice|double[ds]?)\b|(?<![.\d])2\s*vpp.*?(?<![.\d])4\s*vpp",
    "load": r"阻抗|负载|高阻|终端|(?:50|1\s*m)\s*ω|\b(?:impedance|load|termination|high.z)\b",
    "phase": r"相位|不同步|phase|sync",
    "noise": r"噪声|噪音|杂波|noise|noisy",
    "trigger": r"触发|trigger",
    "probe": r"探头|探针|probes?\b",
    "attenuation": r"衰减|倍率|十倍|10倍|attenuat|10[x×]|[x×]10",
    "rms": r"有效值|均方根|rms",
    "offset": r"偏置|零偏|零点|不归零|不为零|offset|non.?zero",
    "reversal": r"反向|换向|反转|revers",
    "fringe": r"条纹|干涉环|圆环|fringe",
    "vibration": r"晃动|不稳定|振动|震动|抖|jitter|unstable|vibrat|shak|drift",
    "wavelength": r"波长|wavelength",
    "resistance": r"电阻|欧姆|resistance|ohms?",
    "range": r"量程|过载|超限|overload|range\b|\bol\b",
    "polarity": r"极性|符号|正负|polarity",
    "magnetic": r"磁场|磁感应|励磁|magnetic",
    "ground": r"地夹|接地|共地|ground",
    "usb": r"u\s*盘|优盘|usb|flash drive",
    "no_signal": r"看不见|看不到|找不到|无信号|没有信号|波形消失|no signal|missing signal",
}
_CONCEPTS = {key: re.compile(pattern) for key, pattern in _ALIASES.items()}
_FILLER = re.compile(
    r"为什么|怎么|如何|什么|是不是|有没有|能否|可以|需要|请问|应该|问题|仪器|设备|读数|"
    r"示波器|信号发生器|函数发生器|发生器|万用表|霍尔效应|迈克尔逊|干涉仪|"
    r"\b(?:a|an|and|are|do|does|for|from|how|in|is|it|of|on|my|the|to|what|why|with|"
    r"oscilloscope|scope|multimeter|generator|interferometer|hall|output)\b"
)


def _terms(text: str) -> Counter:
    text = _normalize(text)
    terms = Counter(":" + key for key, rule in _CONCEPTS.items() if rule.search(text))
    for token in re.findall(r"[a-z][a-z0-9]*|[\u3400-\u9fff]+", _FILLER.sub(" ", text)):
        if token.isascii():
            if len(token) > 1:
                terms["fringe" if token == "fringes" else token] += 1
        else:
            terms.update(token[pos:pos + 2] for pos in range(len(token) - 1))
    return terms


@lru_cache(maxsize=1024)
def _document(primary: str, detail: str) -> Counter:
    words = _terms(primary)
    return words + words + _terms(detail)


def rank(query: str, instrument: str, model: str, records: list[dict], limit: int = 5) -> list[dict]:
    """Rank original rows by weighted term frequency and per-instrument rarity."""
    terms = _terms(query)
    if not terms or limit <= 0:
        return []
    documents = []
    frequency = Counter()
    specified = _normalize(model) not in _UNSPECIFIED
    # Users sometimes enter the product number only in the symptom field.
    if not specified:
        codes = re.findall(r"(?<![a-z0-9])[a-z]{2,6}-?\d{3,}[a-z0-9]*", _normalize(query))
        if len(codes) == 1:
            model = codes[0]
            specified = True
    for row in records:
        if row["instrument"] != instrument:
            continue
        candidate = row.get("model", "")
        matched = compatible(model, candidate)
        if row["kind"] == "simulation" and "dh4512nj" not in _models(model):
            continue
        if specified and not matched and (row["kind"] == "approved" or _models(candidate)):
            continue
        primary = " ".join(row.get(key, "") for key in ("title", "question", "keywords"))
        detail = " ".join(row.get(key, "") for key in ("answer", "conditions", "evidence"))
        words = _document(primary, detail)
        frequency.update(words.keys())
        documents.append((row, words, matched))

    if not documents:
        return []
    n = len(documents)
    average = max(1, sum(words.total() for _, words, _ in documents) / n)
    weights = {term: log1p((n - frequency[term] + 0.5) / (frequency[term] + 0.5)) for term in terms}
    scored = []
    for row, words, matched in documents:
        hits = terms.keys() & words.keys()
        if not hits:
            continue
        # Avoid ranking a single incidental character pair in an unrelated long query.
        if len(hits) == 1 and len(terms) > 4 and not next(iter(hits)).startswith(":"):
            continue
        norm = 1.4 * (0.35 + 0.65 * words.total() / average)
        score = sum(weights[t] * words[t] / (words[t] + norm) for t in hits)
        if matched:
            score *= 1.45
        if row["kind"] in {"approved", "manual", "reference"}:
            score *= 1.25
        if _normalize(query) == _normalize(row.get("question", "")):
            score *= 3
        scored.append((score, row))
    scored.sort(key=lambda pair: pair[0], reverse=True)
    if not scored:
        return []
    threshold = 0.24 * scored[0][0]
    return [row for score, row in scored[:limit] if score >= threshold]
