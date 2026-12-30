"""Bounded, local log summaries. Only recognised tokens leave the parser."""
from collections import Counter
from io import StringIO
import re

from .analysis_errors import InvalidInput
from .diagnostic_guard import hazard


_TIME = re.compile(
    r"^\[?((?:[0-9]{4}[-/][01][0-9][-/][0-3][0-9][T ])?"
    r"(?:[01][0-9]|2[0-3]):[0-5][0-9]:[0-5][0-9](?:[.,][0-9]{1,9})?"
    r"(?:Z|[+-][0-2][0-9]:[0-5][0-9])?)\]?(?=$|[\s,;])"
)
_MARKER = r"\b(?:errors?|err|fault|fatal|critical|fail(?:ed|ure)?)\b|错误|报错|出错|失败|异常"
_ERROR = re.compile(_MARKER, re.I)
_WARN = re.compile(r"\bwarn(?:ing)?s?\b|警告|告警", re.I)
_START = re.compile(r"^\[?(?:\b(?:debug|info|warn(?:ing)?|trace)\b|警告|告警|" + _MARKER + ")", re.I)
# Negative SCPI responses such as -113,"Undefined header" can lack a severity tag.
# Other numeric codes need a label to avoid treating ordinary readings as faults.
_CODE = re.compile(
    r'(?<![\w.])(-[0-9]{1,3})(?=\s*,\s*["\'])|'
    r"\b(VI_ERROR_(?:TMO|RSRC_NFOUND|IO|INV_OBJECT|CONN_LOST)|E[0-9]{2,6})\b|"
    r"(?:\b(?:SYST(?:EM)?:ERR(?:OR)?|err(?:or)?(?:[ _-]?code)?|VISA|SCPI)\b\??|错误码?|报错|出错)"
    r"\s*(?:(?:[:=#：]|->)\s*)?(0x[0-9a-f]{1,8}|-[0-9]{1,10}|\+?[0-9]{1,6})(?![\w.\-])", re.I,
)
_CLEAR = re.compile(
    r"\b(?:no errors?|0 errors?)\b|无错误|没有错误|无异常|"
    r"(?:\berr(?:or)?s?(?:[ _-]?code)?\b\??|错误码?)\s*(?:(?:[:=：]|->)\s*)?"
    r"[+-]?(?:0x)?0+(?![\w.])",
    re.I,
)
_TERM = re.compile(
    r"\b(?:time[ -]?out|timed out|undefined header|syntax error|execution error|overload|"
    r"overrange|overflow|disconnected|out of range|not connected)\b|超时|超量程|过载|溢出|断开连接", re.I,
)


def looks_like_log(text: str) -> bool:
    """Route ambiguous .txt files from their first nonblank line, never all rows."""
    line = text[:8192].lstrip().partition("\n")[0].partition("\r")[0].replace("−", "-")
    if re.match(r"^(?:error|误差)\s*(?:\([^)]*\)|\[[^\]]*\])?\s*[,;\t]", line, re.I):
        return False
    return bool(_TIME.match(line) or _START.match(line) or _CODE.search(line)
                or re.match(r'^\+?0\s*,\s*"no error"', line, re.I)
                or (not re.search(r"[,;\t]", line) and hazard(line)))


def inspect_log(text: str) -> dict:
    """Count lines containing markers, preserving file order, not assumed causality."""
    if len(text) > 5 * 1024 * 1024 or "\x00" in text:
        raise InvalidInput("请提供不超过 5 MiB 的纯文本日志。")
    codes, terms = Counter(), Counter()
    excerpt = []
    errors = warnings = total = 0
    danger = False
    for index, line in enumerate(StringIO(text, newline=None), start=1):
        if index > 100_000 or len(line.rstrip("\n")) > 8192:
            raise InvalidInput("日志最多 10 万行，每行不得超过 8192 个字符。")
        line = line.strip().replace("−", "-")
        if not line:
            continue
        total += 1
        danger = danger or hazard(line)
        stamp = _TIME.match(line)
        line = _CLEAR.sub(" ", line)
        found = list(dict.fromkeys(m[m.lastindex].upper() for m in _CODE.finditer(line)))
        found = [v for v in found if not re.fullmatch(r"[+-]?(?:0X)?0+", v)]
        words = list(dict.fromkeys(m[0].casefold() for m in _TERM.finditer(line)))
        codes.update(found)
        terms.update(words)
        error = bool(found or _ERROR.search(line))
        warning = bool(_WARN.search(line))
        errors += error
        warnings += warning
        if len(excerpt) < 8 and (error or warning or words):
            # Do not forward arbitrary messages, paths, serial numbers or instructions.
            tokens = [f"第 {index} 行", stamp[1] if stamp else "", "错误" if error else "",
                      "警告" if warning else "", *found[:2], *words[:2]]
            excerpt.append(" · ".join(filter(None, tokens)))
    if not total:
        raise InvalidInput("日志为空，请选择有内容的文件。")
    fields = []
    cautions = []
    if danger:
        message = "安全风险，请暂停操作，联系现场负责人。"
        fields.append({"label": "安全提示", "value": message})
        cautions.append(message)
    for label, counter in (("错误码", codes), ("日志关键词", terms)):
        if counter:
            values = "、".join(f"{k} × {v}" for k, v in counter.most_common(6))
            fields.append({"label": label, "value": values})
    if excerpt:
        cautions.append("标记可能误判或漏检，请结合原始日志和仪器手册核对。")
    elif not danger:
        cautions.append("未识别到错误、警告或常见关键词，不能据此判定仪器正常。")
    return {
        "kind": "log", "fields": fields, "text": "\n".join(excerpt),
        "metrics": [{"label": "非空行", "value": str(total)},
                    {"label": "错误标记行", "value": str(errors)},
                    {"label": "警告标记行", "value": str(warnings)}],
        "methods": ["按行匹配中英文标记。同一行相同代码或关键词只计一次，每类列出最常见的 6 项。",
                    "仅摘录前 8 条匹配行的时间、标记和部分代码或关键词，按文件顺序排列。"],
        "warnings": cautions,
    }
