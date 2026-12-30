"""Conservative local routing checks, applied before ranking or model selection."""
import re
import unicodedata

from .retrieval import compatible


def _normalized(text):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", text).casefold())


_HAZARD = re.compile(
    r"安全风险|冒烟|冒煙|起火|焦味|烧焦|烧糊|烧毁|火花|火灾|着火|冒火|过热|烫手|电弧|"
    r"触电|电击|漏电|高压|市电|带电|联锁|拆机|开盖|拆开|短路|裸露导线|"
    r"激光对准|对准激光|直视|断开保护地|绕过保护|"
    r"smok(?:e|ing)|spark|burn(?:ing|t)|overheat|(?<![a-z])fire(?![a-z])|"
    r"electric(?:al)?\s*shock|electrocut|high\s*voltage|(?<![a-z])mains(?![a-z])|interlock|"
    r"chassis (?:is |feels )?(?:very )?hot|hot chassis|melting plastic|plastic (?:is )?melting|"
    r"short\s*circuit|arc\s*flash|live\s+(?:wire|circuit)|exposed\s+(?:wire|conductor)|"
    r"(?:open|remove)(?:\s+the)?\s+(?:case|cover|enclosure)|laser\s+alignment|align\s+(?:the\s+)?laser"
)


# Escalation cues only. Absence of a match cannot establish safe conditions.
_VOLTAGE_CUE = re.compile(
    r"千伏|(?<![a-z])(?:kv|kilovolts?)(?![a-z])|"
    r"(?<![a-z0-9.])(?<!\d,)[1-9]\d{2,}(?:[.,]\d+)?\s*"
    r"(?:伏|v(?:olts?|pp|rms|ac|dc)?(?![a-z]))"
)


def hazard(text: str) -> bool:
    # Treat common log separators like spaces, e.g. HIGH_VOLTAGE.
    normalized = re.sub(r"[_‐‑–-]+", " ", _normalized(text))
    return bool(_HAZARD.search(normalized) or _VOLTAGE_CUE.search(normalized))


_RESISTANCE = re.compile(r"电阻|测(?:低|高)?阻|欧姆|ω|resist(?:ance|or)|ohm")
_POWER = re.compile(
    r"外[加接]电压|外接电源|(?:电阻|两端|电路|负载)(?:两端|上)?(?:仍|还)?"
    r"(?:通电|有\s*(?:电压|电源|[-+]?\d+(?:\.\d+)?\s*(?:[mμ]?v|伏)))|"
    r"(?<![a-z])energi[sz]ed\b|external voltage|"
    r"(?:load|resistor|circuit|device) (?:is )?(?:still )?(?:powered(?! off)|live)"
)
_UNPOWERED = re.compile(
    r"(?:无|未|没有|不|没)(?:外[加接]电压|外接电源)|"
    r"(?:not |de[ -]?)energi[sz]ed|(?:no |without )external voltage"
)


def energized_resistance(text: str) -> bool:
    """Flag electrical supply cues specifically in resistance questions."""
    text = _normalized(text)
    return bool(_RESISTANCE.search(text) and _POWER.search(_UNPOWERED.sub("", text)))


# Only compare model codes belonging to the same type of instrument. A scope
# mentioned alongside a generator is often the readout, not a conflicting model.
_FAMILIES = {
    "awg": r"awg|afg|dg|sdg",
    "scope": r"tbs|tds|dpo|mso|mdo|ds|sds",
    "dmm": r"dmm|fluke",
}


def _model_conflict(q, text):
    family = _FAMILIES.get(q.instrument)
    if not family or not q.model:
        return False
    code = rf"(?<![a-z0-9])(?:{family})[- ]?\d{{3,}}[a-z0-9]*"
    if not re.search(code, _normalized(q.model)):
        return False
    return any(not compatible(q.model, other) for other in re.findall(code, text))


# A generator calibrated for a 50 Ω load can feed a 1 MΩ input. Only a
# receiver or *actual* load label contradicts the confirmed high impedance.
_LINK = r"\s*(?:[:=]|为|是|设为|接入|(?:is )?set (?:to|at)|is|at|of)?\s*"
_FIFTY = r"(?:50(?:\.0+)?|fifty|五十)[ -]?(?:ω|ohms?(?![a-z])|欧)"
_ACTUAL = r"(?:实际(?:总|等效)?负载|总负载|(?:actual|effective) load(?: impedance)?)"
_RECEIVER = (
    r"(?:示波器(?:输入端?)?|(?:输入|负载端)阻抗|(?:外接)?终端|ch\d|"
    r"scope(?: input)?|input impedance|external terminat(?:ion|or)|terminated (?:at|with))"
)
_RECEIVER_VALUE = re.compile(
    rf"(?:{_ACTUAL}|{_RECEIVER}){_LINK}(\d{{1,12}}(?:\.\d{{1,9}})?)[ -]?"
    r"(mega|[μmk兆千]?)\s*(?:ω|ohms?(?![a-z])|欧)", re.I,
)
_TERMINATED = re.compile(
    rf"{_ACTUAL}\s*(?:不是高阻|非高阻|is not high[- ]?z)|"
    rf"(?:{_ACTUAL}|{_RECEIVER}){_LINK}{_FIFTY}|"
    rf"(?:已接|外接|接入)\s*{_FIFTY}\s*终端|{_FIFTY}\s*terminat(?:ion|or)"
)
_WRONG_SETUP = re.compile(
    r"(?:信号|输出|波形|signal|waveform)" + _LINK + r"(?:方波|脉冲|三角波|(?:a )?(?:square|pulse|triangle))|"
    r"非正弦|不是正弦|non[- ]sinusoidal|"
    r"(?:发生器负载|输出负载|generator load)" + _LINK + r"(?:高阻|high[- ]?z)"
)


def _contradicts_high(raw, text):
    if _TERMINATED.search(text):
        return True
    # Preserve SI prefix case. 1 mΩ and 1 MΩ differ by nine orders of magnitude.
    units = {"M": 1, "mega": 1, "兆": 1, "k": 1000, "千": 1000, "": 1_000_000}
    for reading, prefix in _RECEIVER_VALUE.findall(raw):
        if float(reading) != units.get(prefix if prefix == "M" else prefix.lower()):
            return True
    return False


def conflict(q) -> str:
    """Return a referral reason only for directly incompatible evidence."""
    inputs = [q.question, q.context, *(o.summary for o in q.observations)]
    raw = " • ".join(" ".join(unicodedata.normalize("NFKC", item).split()) for item in inputs)
    text = raw.casefold()
    if _model_conflict(q, text):
        return "同类仪器的型号与所选型号不一致，请核实实际使用的型号。"
    if q.instrument == "awg":
        if q.setup == "yes" and _WRONG_SETUP.search(text):
            return "波形或发生器负载与已确认的前提不一致，请核实信号类型和负载标称。"
        if q.load == "high" and _contradicts_high(raw, text):
            return "记录中的输入或终端与确认的 1 MΩ 高阻负载不一致，请核对实际总负载。"
        if q.load == "matched" and re.search(rf"{_ACTUAL}{_LINK}(?:高阻|1\s*(?:mω|megaohms?)|high[- ]?z)", text):
            return "记录中的实际负载与确认的 50 Ω 不一致，请核对实际总负载。"
    return ""
