"""Conservative instrument suggestions from explicit screen or transcript text."""
import re
import unicodedata


# Use ASCII boundaries so Chinese can touch a model code. Never repair an OCR
# lookalike (e.g. O vs. 0) in a measurement or model identifier.
_NAMES = {
    "scope": r"示波器|oscilloscope|scope",
    "awg": r"(?:波形|信号|函数)发生器|(?:function|signal|waveform)[ -]+generator|awg|afg",
    "dmm": r"万用表|多用表|multimeter|multi-meter|dmm",
}
_CODES = {
    "scope": (r"(?:tbs|tds|mdo|mso|dpo|dsox?|sds|dho|ds)[ -]?\d{3,5}[a-z]?"
              r"(?:-edu|-e)?|dso\d[a-z]\d{2}|mso[ -]?\d{2}|pxi-5122"),
    "awg": r"(?:awg|afg)[ -]?\d{4,5}[a-z]?(?: */ *\d{4,5}[a-z]?)?|pxie?-54(?:12|21|33)|33522a",
    "dmm": r"dmm[ -]?\d{4}[a-z]?|(?:usb|pxi)-4065|pxi-407[01]|344(?:01|60|61|65|70)a",
}
_BRANDS = {
    "Tektronix": r"tektronix|泰克",
    "Keithley": r"keithley|吉时利",
    "Keysight": r"keysight|是德科技",
    "Agilent": r"agilent|安捷伦",
    "Rigol": r"rigol|普源精电",
    "NI": r"national instruments|ni",
    "Fluke": r"fluke|福禄克",
}


def _matches(pattern, text):
    return re.finditer(r"(?<![a-z0-9])(?:" + pattern + r")(?![a-z0-9])", text)


def identify(text: str) -> dict:
    text = unicodedata.normalize("NFKC", text).lower().replace("‑", "-").replace("‐", "-")
    text = re.sub(r"(?<=[一-鿿])(?=[a-z0-9])|(?<=[a-z0-9])(?=[一-鿿])", " ", text)
    kinds = {key for key, pattern in _NAMES.items() if any(_matches(pattern, text))}
    codes = set()
    for kind, pattern in _CODES.items():
        for match in _matches(pattern, text):
            code = match.group()
            # A readout like "DMM 1000 mV" is not a nameplate.
            if re.match(r"[a-z]+ \d+(?:\.\d| *(?:[munpkμ]?[vawω]|[kmg]?hz)(?![a-z]))",
                        text[match.start():]):
                continue
            kinds.add(kind)
            codes.add(code.upper().replace(" ", "").replace("/", " / "))

    brands = [name for name, pattern in _BRANDS.items() if any(_matches(pattern, text))]
    result = {"fields": [], "warnings": []}
    if len(kinds) > 1 or len(brands) > 1:
        result["warnings"].append("文字涉及多个仪器类别或厂商，请手动选择需要排查的设备。")
        return result
    if brands:
        result["fields"].append({"label": "厂商", "value": brands[0]})
    if kinds:
        result["instrument"] = next(iter(kinds))
    if len(codes) > 1:
        result["warnings"].append("检测到多个型号，请手动核对铭牌并填写。")
    elif codes:
        result["model"] = next(iter(codes))
    return result
