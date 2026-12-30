"""Bounded, in-memory import of plain laboratory tables. No formula evaluation."""
import csv
from io import BytesIO, StringIO
import json
import re
import zipfile
from zlib import error as ZlibError

from defusedxml import ElementTree as xml
from defusedxml.common import DefusedXmlException

from .analysis_errors import InvalidInput


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028-\u202e\u2066-\u2069\ud800-\udfff]")
MAX_BYTES = 5 * 1024 * 1024
MAX_ROWS, MAX_COLS, MAX_CELLS = 100_000, 64, 400_000
LIMIT = "数据表最多支持 10 万行、64 列和 40 万个数据单元格。"
HEADERS = "请提供非空、不重复且每列不超过 80 个字符的表头。"


def decode_text(data: bytes) -> str:
    encodings = ("utf-16",) if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeError:
            continue
        if not re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", text):
            return text
        break
    raise InvalidInput("请上传有效文本，建议使用 UTF-8 编码。")


def _delimited(data):
    text = decode_text(data).strip("\r\n")
    # Bound the largest physical line before the CSV parser allocates its fields.
    stream = StringIO(text, newline="")
    if any(len(line) > 65536 for line in stream):
        raise InvalidInput("文本行过长，请检查分隔符及换行。")
    stream.seek(0)
    first = stream.readline()
    stream.seek(0)
    sep = next((s for s in ("\t", ";", ",") if s in first), None)
    if sep:
        yield from csv.reader(stream, delimiter=sep, strict=True)
    else:
        for line in stream:
            # Whitespace exports can put a space before an axis unit.
            yield re.split(r"(?<!\s)\s++(?![\[(])", line.strip(), maxsplit=MAX_COLS)


def _object(pairs):
    if len(pairs) > MAX_COLS:
        raise InvalidInput(LIMIT)
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise InvalidInput(HEADERS)
    return obj


def _constant(_):
    raise InvalidInput("JSON 不支持非有限数值。")


def _json_rows(data):
    text = decode_text(data)
    if (text.count("{") + text.count("[") > MAX_ROWS + MAX_COLS + 2
            or text.count(",") > MAX_ROWS + MAX_CELLS + MAX_COLS):
        raise InvalidInput(LIMIT)
    try:
        # Keep the original decimal representation for the numeric validator.
        obj = json.loads(text, object_pairs_hook=_object, parse_float=str, parse_int=str,
                         parse_constant=_constant)
    except (RecursionError, json.JSONDecodeError) as exc:
        raise InvalidInput("JSON 格式错误，请使用记录数组、行数组或等长的列数组。") from exc
    if isinstance(obj, dict) and obj and all(isinstance(v, list) for v in obj.values()):
        if len({len(v) for v in obj.values()}) != 1:
            raise InvalidInput("JSON 各列长度不一致。")
        return list(obj), zip(*obj.values())
    if not isinstance(obj, list) or not obj:
        raise InvalidInput("请提供非空的 JSON 表格。")
    if isinstance(obj[0], dict):
        keys = list(obj[0])
        if not keys or any(not isinstance(row, dict) or row.keys() != obj[0].keys() for row in obj):
            raise InvalidInput("JSON 每条记录的字段必须一致。")
        return keys, ([row[k] for k in keys] for row in obj)
    if isinstance(obj[0], list):
        return None, iter(obj)
    return None, ([v] for v in obj)


def _elements(book, path, tag):
    # Disallow DTDs in addition to entities. Keep at most one worksheet row alive.
    with book.open(path) as stream:
        stack = []
        inside, children = False, 0
        for event, node in xml.iterparse(stream, events=("start", "end"), forbid_dtd=True):
            matched = node.tag.rsplit("}", 1)[-1] == tag
            if event == "start":
                if matched:
                    if inside:
                        raise InvalidInput("工作簿节点嵌套无效。")
                    inside, children = True, 0
                if inside:
                    children += 1
                    if children > 1024:
                        raise InvalidInput("工作簿单行过于复杂。")
                stack.append(node)
                if len(stack) > 32:
                    raise InvalidInput("工作簿 XML 嵌套过深。")
            else:
                stack.pop()
                if matched:
                    yield node
                    inside = False
                if stack and not inside:
                    stack[-1].remove(node)


def _strings(node):
    return "".join(v.text or "" for v in node.findall(".//{*}t"))


def _xlsx_rows(data, warnings):
    # Restrict the import to the first visible table, never follow external links.
    with zipfile.ZipFile(BytesIO(data)) as book:
        parts = book.infolist()
        if (len(parts) > 256 or sum(p.file_size for p in parts) > 20 * 1024 * 1024
                or len(set(book.namelist())) != len(parts)
                or any(p.flag_bits & 1 or p.compress_type not in (0, 8)
                       or p.file_size > max(65536, 200 * p.compress_size)
                       or p.filename.lower().endswith(".bin")
                       or p.filename.lower().startswith("xl/externallinks/") for p in parts)):
            raise InvalidInput("不支持加密、宏、外链、异常压缩或过大的工作簿。")
        sheets = []
        for sheet in _elements(book, "xl/workbook.xml", "sheet"):
            if len(sheets) >= 256:
                raise InvalidInput("工作表数量超限。")
            sheets.append(dict(sheet.attrib))
        if not sheets or sheets[0].get("state", "visible") != "visible":
            raise InvalidInput("请将要分析的数据放在可见的第一个工作表。")
        if len(sheets) > 1:
            warnings.append("仅读取第一个工作表，已忽略其余工作表。")
        rel = next((v for k, v in sheets[0].items() if k.endswith("}id")), None)
        target = ""
        for link in _elements(book, "xl/_rels/workbook.xml.rels", "Relationship"):
            if link.get("TargetMode", "Internal") != "Internal":
                raise InvalidInput("不支持有外链的工作簿。")
            if rel and link.get("Id") == rel:
                if target:
                    raise InvalidInput("工作表引用重复。")
                target = link.get("Target", "")
        if not re.fullmatch(r"(?:/xl/)?worksheets/[\w.-]+\.xml", target):
            raise InvalidInput("无法定位第一个工作表。")
        path = "xl/" + target.removeprefix("/xl/")
        strings = []
        # Count logical content as well as ZIP members. A single long shared
        # string may be referenced by hundreds of thousands of small cells.
        shared_chars = 0
        if "xl/sharedStrings.xml" in book.namelist():
            for item in _elements(book, "xl/sharedStrings.xml", "si"):
                if len(strings) >= MAX_CELLS + MAX_COLS:
                    raise InvalidInput(LIMIT)
                strings.append(_strings(item))
        warnings.append("XLSX 使用存储值，忽略显示格式。请核对日期、百分比和单位。")
        width = None
        for n, node in enumerate(_elements(book, path, "row"), 1):
            if node.get("r", str(n)) != str(n):
                raise InvalidInput("工作表行号不连续，请检查空行。")
            row = []
            for cell in node.findall("{*}c"):
                match = re.fullmatch(r"([A-Z]{1,2})([0-9]+)", cell.get("r", ""))
                if not match or match[2] != str(n):
                    raise InvalidInput("工作表单元格地址无效。")
                col = 0
                for c in match[1]:
                    col = col * 26 + ord(c) - 64
                if not len(row) < col <= MAX_COLS:
                    raise InvalidInput("工作表列顺序错误或列数超限。")
                if cell.find("{*}f") is not None:
                    raise InvalidInput("工作表含公式，请先复制并粘贴为值。")
                kind = cell.get("t", "n")
                value = cell.findtext("{*}v")
                if kind == "inlineStr":
                    value = _strings(cell)
                elif kind == "s":
                    if not value or len(value) > 6 or not value.isdecimal() or int(value) >= len(strings):
                        raise InvalidInput("工作表字符串引用无效。")
                    value = strings[int(value)]
                    shared_chars += len(value)
                    if shared_chars > 20 * 1024 * 1024:
                        raise InvalidInput("共享字符串展开后过大，请简化工作表。")
                elif kind not in ("n", "str", "d"):
                    raise InvalidInput("请先移除工作表中的错误值、布尔值及不支持的数据类型。")
                row.extend([None] * (col - len(row) - 1))
                row.append(value)
            if width is None:
                width = len(row)
            yield row + [None] * (width - len(row))


def _is_number(value):
    if value is None:
        return False
    try:
        float(value.replace("−", "-"))
        return True
    except (ValueError, OverflowError):
        return False


def parse_table(data: bytes, suffix: str) -> tuple[list[str], list[list], list[str]]:
    """Return unique headings, rectangular uncoerced rows, and import caveats."""
    if not data or len(data) > MAX_BYTES:
        raise InvalidInput("请提供不超过 5 MiB 的非空文件。")
    names, rows, warnings = None, [], []
    if suffix == ".xlsx":
        source = _xlsx_rows(data, warnings)
    elif suffix == ".json":
        names, source = _json_rows(data)
    elif suffix in (".csv", ".txt"):
        source = _delimited(data)
    else:
        raise InvalidInput("不支持此表格格式。")
    try:
        for row in source:
            if not isinstance(row, (list, tuple)) or not row:
                raise InvalidInput("请移除空行，检查表格的每一行。")
            if len(row) > MAX_COLS:
                raise InvalidInput(LIMIT)
            if any(v is not None and (not isinstance(v, str) or len(v) > 4096
                   or _CONTROL.search(v)) for v in row):
                raise InvalidInput("仅支持普通文本、有限数值或空值，不能嵌套数据。")
            if names is None:
                if not any(_is_number(v) for v in row):
                    names = row
                    if isinstance(names[0], str):
                        names[0] = names[0].removeprefix("#")
                    continue
                names = [f"C{i+1}" for i in range(len(row))]
                warnings.append("首行按数据读取，已自动生成列名。")
            if len(row) != len(names):
                raise InvalidInput("数据行列数不一致，请检查表头和分隔符。")
            if len(rows) >= MAX_ROWS or (len(rows) + 1) * len(names) > MAX_CELLS:
                raise InvalidInput(LIMIT)
            rows.append(row if isinstance(row, list) else list(row))
    except (xml.ParseError, DefusedXmlException, zipfile.BadZipFile, ZlibError,
            UnicodeError, EOFError, NotImplementedError, LookupError) as exc:
        raise InvalidInput("无法安全读取工作簿，请另存为普通 XLSX 或 CSV。") from exc
    except csv.Error as exc:
        raise InvalidInput("请检查分隔符、字段长度和引号。") from exc
    if not rows or not names:
        raise InvalidInput("未找到数据行。")
    names = [v.strip() if isinstance(v, str) else "" for v in names]
    if len(set(names)) != len(names) or any(not v or len(v) > 80
            or _CONTROL.search(v) for v in names):
        raise InvalidInput(HEADERS)
    return names, rows, warnings
