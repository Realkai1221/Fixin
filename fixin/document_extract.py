"""Convert a bounded, untrusted engineer upload into plain text for local review."""

from io import BytesIO, StringIO
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading

MAX_BYTES = 25 * 1024 * 1024
MAX_CHARS = 1_000_000
MAX_PAGES = 3000
FORMATS = {".pdf": "pdf", ".docx": "docx", ".txt": "txt", ".md": "md",
           ".markdown": "md", ".csv": "csv", ".xlsx": "xlsx"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\ud800-\udfff]")
_HIDDEN = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
_FAILURE = "无法安全读取文件，请核对格式和完整性，或改用获授权的静态版本。"
_BUSY = threading.BoundedSemaphore(2)


class _Invalid(ValueError):
    """Only fixed, public messages from our own validators may leave the worker."""


class _Text:
    def __init__(self):
        self.buffer = StringIO()
        self.truncated = False
        self.original_available = True
        self.notice = []

    def add(self, value: str):
        if self.truncated:
            return
        value = value.replace("\r\n", "\n").replace("\r", "\n")
        value = _HIDDEN.sub(" ", _CONTROL.sub(" ", value)).strip()
        if not value:
            return
        if self.buffer.tell():
            value = "\n" + value
        remaining = MAX_CHARS - self.buffer.tell()
        self.truncated = len(value) > remaining
        self.buffer.write(value[:remaining])

    def result(self, kind, pages):
        text = self.buffer.getvalue().strip()
        if not text and not self.original_available:
            raise _Invalid("PDF 包含附件且未提取到正文。请先移除附件并导出静态文档。")
        if not text:
            self.notice.append("未提取到可检索文字。扫描件未做 OCR，请核对原件并手动填写摘要。")
        if self.truncated and (kind != "pdf" or self.buffer.tell() == MAX_CHARS):
            self.notice.append("正文超过 100 万字符，已截断索引，请核对完整原件。")
        return {"text": text, "format": kind, "pages": pages,
                "original_available": self.original_available,
                "truncated": self.truncated, "notice": " ".join(self.notice)}


def _plain(data: bytes, kind: str, out: _Text):
    encodings = ("utf-16",) if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "gb18030")
    for codec in encodings:
        try:
            text = data.decode(codec)
            break
        except UnicodeError:
            continue
    else:
        raise _Invalid("无法读取文本编码，请另存为 UTF-8 后重试。")
    if not text.strip() or text.lstrip().startswith("%PDF-") or _CONTROL.search(text):
        raise _Invalid("请上传非空纯文本，检查是否包含二进制内容或控制字符。")
    # Preserve scientific notation, columns and units. Never render Markdown or evaluate CSV.
    if kind == "csv" and re.search(r'(?:^|[,;\t\n\r])(?: *")? *(?:=|[-+@][a-zA-Z_.]+\s*[(|])', text):
        raise _Invalid("CSV 含疑似公式，请先将相关单元格转为值。")
    out.add(text)
    if not out.buffer.tell():
        raise _Invalid("文本没有可见内容，请检查文件。")


def _office_nodes(book, path, keep=()):
    """Stream completed tags for inspection, or retain only the selected subtrees."""
    from defusedxml import ElementTree as xml

    stack, retained = [], None
    with book.open(path) as stream:
        for event, node in xml.iterparse(stream, events=("start", "end"), forbid_dtd=True):
            if event == "start":
                stack.append(node)
                if len(stack) > 64:
                    raise _Invalid("Office 文档的 XML 嵌套过深。")
                if keep and retained is None and node.tag.rsplit("}", 1)[-1] in keep:
                    retained = node
            else:
                if not keep or node is retained:
                    yield node
                    retained = None
                stack.pop()
                if retained is None and stack:
                    stack[-1].remove(node)


def _word_field(node, tag, fields):
    # An instruction may span many runs. Nested fields in a TOC result are common,
    # but never accept a field generating part of another instruction.
    invalid = "文档包含动态引用或不支持的域，请先将域转换为普通文本。"
    if tag in ("instrtext", "delinstrtext"):
        if not fields or fields[-1] is None:
            raise _Invalid(invalid)
        fields[-1].append(node.text or "")
        return
    attrs = {k.rsplit("}", 1)[-1]: v for k, v in node.items()}
    if tag == "fldsimple":
        code = attrs.get("instr", "")
    else:
        action = attrs.get("fldCharType")
        if action == "begin" and len(fields) < 32 and (not fields or fields[-1] is None):
            fields.append([])
            return
        if action not in ("separate", "end") or not fields:
            raise _Invalid(invalid)
        current = fields.pop()
        if action == "separate":
            fields.append(None)
        if current is None and action == "end":
            return
        code = "".join(current or ())
    if (len(code) > 4096 or not re.fullmatch(
            r"\s*(?:PAGE|NUMPAGES|SECTIONPAGES|TOC|PAGEREF|REF|SEQ|STYLEREF|SECTION|TITLE)\b"
            r"[\w\s\"'*#.,\\-]*", code, re.I)):
        raise _Invalid(invalid)


def _local_print_range(node):
    # Excel writes print areas and autofilters as names. Only local cell ranges are safe here.
    if node.get("name") not in ("_xlnm.Print_Area", "_xlnm.Print_Titles", "_xlnm._FilterDatabase"):
        return False
    cell = r"(?:\$?[A-Z]{1,3}(?:\$?[0-9]{1,7})?|\$?[0-9]{1,7})"
    ref = rf"(?:'(?:[^'\\:/\[\]]|'')+'|[\w.]+)!{cell}(?::{cell})?"
    text = (node.text or "").strip()
    return len(text) <= 4096 and re.fullmatch(rf"{ref}(?:,{ref})*", text, re.I)


def _check_office(book, kind):
    # Check every member, including hidden sheets and parts beyond the preview limit.
    parts = book.infolist()
    if (len(parts) > 512 or len({p.filename.casefold() for p in parts}) != len(parts)
            or sum(p.file_size for p in parts) > 48 * 1024 * 1024):
        raise _Invalid("Office 文档包含过多、过大或重复的文件。")
    main = "word/document.xml" if kind == "docx" else "xl/workbook.xml"
    roots = {"[Content_Types].xml": "types", "_rels/.rels": "relationships",
             main: "document" if kind == "docx" else "workbook"}
    if not roots.keys() <= set(book.namelist()):
        raise _Invalid("Office 文档缺少必要的文件，请检查格式。")
    unsafe = re.compile(r"macro|vba|activex|oleobject|embedded|embeddings/|externallink|"
                        r"encrypted|webextension|querytables/|/(?:package|control|afchunk|connections\.xml)$", re.I)
    count = 0
    for part in parts:
        path = part.filename.casefold()
        if (part.orig_filename != part.filename or "\\" in path or "%" in path or ":" in path
                or any(v in ("", ".", "..") for v in path.removesuffix("/").split("/"))
                or (part.external_attr >> 16) & 0o170000 not in (0, 0o040000, 0o100000)
                or part.flag_bits & 0x2041 or part.compress_type not in (0, 8)
                or part.file_size > min(24 * 1024 * 1024, max(65536, 200 * part.compress_size))
                or unsafe.search(path)):
            raise _Invalid("不支持加密、宏、嵌入对象或异常压缩的 Office 文档。")
        if part.is_dir() and not part.file_size:
            continue
        if re.fullmatch(r"(?:(?:word|xl)/media/[^/]+|docprops/thumbnail)\.(?:png|jpe?g|gif|bmp|tiff?)", path):
            # Verify the ZIP entry and CRC without decoding image content.
            with book.open(part) as stream:
                while stream.read(65536):
                    pass
            continue
        if not path.endswith((".xml", ".rels")):
            raise _Invalid("文档包含不支持的附件或二进制内容。")
        ids, fields, tag = set(), [], ""
        for node in _office_nodes(book, part):
            count += 1
            if count > 1_000_000:
                raise _Invalid("Office 文档过于复杂，请拆分后上传。")
            tag = node.tag.rsplit("}", 1)[-1].lower()
            if tag == "relationship":
                target, key = node.get("Target", "").strip(), node.get("Id")
                if (not target or not key or key in ids or target.startswith("//")
                        or re.search(r"[:%\\]", target) or node.get("TargetMode", "Internal") != "Internal"):
                    raise _Invalid("不支持外部链接或引用异常的 Office 文档。")
                ids.add(key)
            if (tag in ("object", "oleobject", "altchunk", "control", "encrypteddata", "externalreference",
                        "ddelink", "flddata", "bindata")
                    or unsafe.search(node.get("ContentType", "")) or unsafe.search(node.get("Type", ""))):
                raise _Invalid("不支持宏、嵌入对象或外部内容。")
            if tag in ("fldchar", "fldsimple", "instrtext", "delinstrtext"):
                _word_field(node, tag, fields)
            if kind == "xlsx" and (tag in ("f", "formula1", "formula2") or tag.endswith("formula")
                                   or tag == "definedname" and not _local_print_range(node)):
                raise _Invalid("工作簿含公式或命名引用，请先复制并粘贴为值。")
        if fields or tag != roots.get(part.filename, tag):
            raise _Invalid("Office 文档结构无效。")


def _word_text(book, out):
    out.notice.append("仅提取正文和表格段落，忽略图片、页眉、页脚及排版。")
    for paragraph in _office_nodes(book, "word/document.xml", {"p"}):
        line = []
        for run in paragraph.iterfind(".//{*}r"):
            if run.find("{*}rPr/{*}vanish") is not None:
                continue
            for item in run:
                tag = item.tag.rsplit("}", 1)[-1]
                if tag in ("t", "tab", "br", "cr"):
                    line.append((item.text or "") if tag == "t" else "\t" if tag == "tab" else "\n")
        if line:
            out.add("".join(line))
        if out.truncated:
            break


def _sheet_string(item):
    # Ignore pronunciation guides and styling in rich text.
    if item is None:
        return ""
    return (item.findtext("{*}t") or "") + "".join(t.text or "" for t in item.findall("{*}r/{*}t"))


def _sheet_text(book, out):
    out.notice.append("仅提取可见工作表和行列的存储值。行首尾空白和排版不保留，请核对日期、百分比和单位。")
    links = {r.get("Id"): r.get("Target", "") for r in
             _office_nodes(book, "xl/_rels/workbook.xml.rels", {"Relationship"})}
    strings = []
    if "xl/sharedStrings.xml" in book.namelist():
        strings = [_sheet_string(item) for item in _office_nodes(book, "xl/sharedStrings.xml", {"si"})]
    seen, budget = set(), 48 * 1024 * 1024
    for sheet in _office_nodes(book, "xl/workbook.xml", {"sheet"}):
        rel = next((v for k, v in sheet.items() if k.endswith("}id")), None)
        target = links.get(rel, "")
        path = "xl/" + target.removeprefix("/xl/")
        if path in seen or not re.fullmatch(r"(?:/xl/)?worksheets/[\w.-]+\.xml", target):
            raise _Invalid("工作表引用无效。")
        seen.add(path)
        if sheet.get("state", "visible") != "visible":
            continue
        hidden = bytearray(16385)
        default_hidden = "0"
        for node in _office_nodes(book, path, {"sheetFormatPr", "col", "row"}):
            tag = node.tag.rsplit("}", 1)[-1]
            if tag == "sheetFormatPr":
                default_hidden = node.get("zeroHeight", "0")
                continue
            if tag == "col":
                if node.get("hidden", "0") not in ("0", "false") or float(node.get("width", "1")) == 0:
                    lo, hi = int(node.get("min", "0")), int(node.get("max", "0"))
                    if not 1 <= lo <= hi <= 16384:
                        raise _Invalid("工作表列范围无效。")
                    hidden[lo:hi + 1] = b"\x01" * (hi - lo + 1)
                continue
            if node.get("hidden", default_hidden) not in ("0", "false") or float(node.get("ht", "1")) == 0:
                continue
            row, size = [], 0
            for cell in node.findall("{*}c"):
                match = re.fullmatch(r"([A-Z]{1,3})[0-9]{1,7}", cell.get("r", ""))
                if not match:
                    raise _Invalid("工作表单元格地址无效。")
                col = 0
                for char in match[1]:
                    col = col * 26 + ord(char) - 64
                if not len(row) < col <= 16384:
                    raise _Invalid("工作表列顺序或范围无效。")
                if hidden[col]:
                    continue
                kind, value = cell.get("t", "n"), cell.findtext("{*}v") or ""
                if kind == "s":
                    if not re.fullmatch("[0-9]{1,7}", value) or int(value) >= len(strings):
                        raise _Invalid("工作表字符串引用无效。")
                    value = strings[int(value)]
                elif kind == "inlineStr":
                    value = _sheet_string(cell.find("{*}is"))
                elif kind not in ("n", "d", "str", "b"):
                    raise _Invalid("请移除工作表中的错误值或不支持的类型。")
                # Bound expansion of sparse cells and repeated shared strings.
                gap = col - len(row)
                budget -= len(value) + gap
                if budget < 0:
                    raise _Invalid("工作表展开后过大，请拆分后上传。")
                row.extend([""] * (gap - 1))
                row.append(value[:MAX_CHARS + 1])
                size += len(value) + gap
                if size > MAX_CHARS + 1:
                    break
            if row:
                out.add("\t".join(row))
            if out.truncated or size > MAX_CHARS + 1:
                out.truncated = True
                return


def _office(data: bytes, kind: str, out: _Text) -> None:
    import zipfile
    import zlib
    from defusedxml import ElementTree as xml

    if (kind not in ("docx", "xlsx") or not data.startswith(b"PK\x03\x04")
            or len(data) > MAX_BYTES or data.count(b"PK\x01\x02") > 512):
        raise _Invalid("Office 文件格式异常或内容过多。")
    try:
        with zipfile.ZipFile(BytesIO(data)) as book:
            _check_office(book, kind)
            if kind == "docx":
                _word_text(book, out)
            else:
                _sheet_text(book, out)
    except _Invalid:
        raise
    except (zipfile.BadZipFile, zlib.error, xml.ParseError, EOFError, LookupError,
            ValueError, RuntimeError, OverflowError) as exc:
        raise _Invalid("无法安全读取文档，请另存为普通 DOCX 或 XLSX。") from exc


def _check_pdf(root) -> bool:
    """Check the document graph, deliberately skipping embedded attachment trees."""
    from pypdf.generic import IndirectObject, StreamObject

    def resolve(value):
        return value.get_object() if isinstance(value, IndirectObject) else value

    pending, seen = [root], set()
    budget = 1_000_000
    rejected = "PDF 含脚本、外部资源或主动操作，请导出为静态文档。"
    has_attachments = False
    attachment_keys = {"/EmbeddedFiles", "/EF", "/AF"}
    while pending:
        if budget < 0 or len(seen) > 150_000:
            raise _Invalid("PDF 结构过于复杂，请拆分后上传。")
        node = pending.pop()
        if isinstance(node, IndirectObject):
            key = (node.idnum, node.generation)
            if key in seen:
                continue
            seen.add(key)
            node = resolve(node)
        if isinstance(node, dict):
            action = resolve(node.get("/S"))
            if (action in ("/JavaScript", "/Launch", "/ImportData", "/SubmitForm", "/GoToE",
                           "/GoToR", "/Rendition", "/Movie", "/Sound", "/RichMediaExecute")
                    or resolve(node.get("/Type")) == "/EmbeddedFile"
                    or any(k in node for k in ("/JS", "/JavaScript", "/RichMediaContent", "/XFA", "/AA"))
                    or isinstance(node, StreamObject) and "/F" in node):
                raise _Invalid(rejected)
            if resolve(node.get("/Type")) == "/Filespec" and "/EF" not in node:
                raise _Invalid(rejected)
            # Ordinary printed hyperlinks in manuals are inert here. Never follow them.
            if action == "/URI":
                uri = resolve(node.get("/URI"))
                if not isinstance(uri, str) or not re.match(r"(?:https?://|mailto:|tel:)", uri.strip(), re.I):
                    raise _Invalid(rejected)
            opening = resolve(node.get("/OpenAction"))
            if isinstance(opening, dict) and resolve(opening.get("/S")) != "/GoTo":
                raise _Invalid(rejected)
            if not attachment_keys.isdisjoint(node):
                has_attachments = True
                children = [v for k, v in node.items() if k not in attachment_keys]
            else:
                children = node.values()
        elif isinstance(node, list):
            children = node
        else:
            continue
        budget -= len(children)
        pending.extend(v for v in children if isinstance(v, (dict, list, IndirectObject)))
    return has_attachments


def _pdf(data: bytes, out: _Text) -> int:
    import time
    from pypdf import PdfReader, overwrite_configuration

    if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-4096:]:
        raise _Invalid("请上传完整的 PDF 文件。")
    # These decoder settings and pypdf's decoded-stream cache are worker-local.
    cap = 32 * 1024 * 1024
    overwrite_configuration(
        zlib_maximum_output_length=cap, lzw_maximum_output_length=cap,
        run_length_maximum_output_length=cap, array_based_stream_maximum_output_length=cap,
        # These limits count tree nodes and page dictionary fields respectively.
        page_tree_maximum_entries=MAX_PAGES * 2, page_tree_maximum_page_entries=MAX_PAGES * 32,
    )
    pdf = PdfReader(BytesIO(data), xref_stream_maximum_entries=200_000, xref_rebuild_maximum_entries=200_000)
    if pdf.is_encrypted:
        raise _Invalid("此 PDF 受保护，无法归档。请改用获授权的静态版本。")
    root = pdf.root_object
    if int(root["/Pages"]["/Count"]) > MAX_PAGES:
        raise _Invalid("PDF 不能超过 3000 页，请拆分后上传。")
    if _check_pdf(root):
        out.original_available = False
        out.notice.append("PDF 含嵌入附件，仅保存提取的正文。未读取附件，原件未归档，无法下载。")
    count = len(pdf.pages)
    if not 0 < count <= MAX_PAGES:
        raise _Invalid("请上传 1 到 3000 页的 PDF 文件。")
    blank = 0
    for number, page in enumerate(pdf.pages, 1):
        if time.process_time() > 25:
            out.truncated = True
            out.notice.append(f"已达到解析时间上限，检索范围仅含前 {number - 1} 页。")
            break
        text = _HIDDEN.sub(" ", _CONTROL.sub(" ", page.extract_text() or "")).strip()
        if text:
            out.add(f"第 {number} 页\n{text}")
            if out.truncated:
                break
        else:
            blank += 1
    if blank and out.buffer.tell():
        out.notice.append(f"有 {blank} 页未提取到文字，图片请核对原件。")
    return count


def _limit_worker():
    """Limits apply only to this disposable process, never the web server."""
    memory = 640 * 1024 * 1024
    if os.name == "posix":
        import resource

        def limit(key, maximum):
            _, hard = resource.getrlimit(key)
            value = maximum if hard == resource.RLIM_INFINITY else min(maximum, hard)
            resource.setrlimit(key, (value, value))

        limit(resource.RLIMIT_CPU, 35)
        limit(resource.RLIMIT_CORE, 0)
        if sys.platform == "darwin":
            # Darwin does not enforce a Linux-style address-space ceiling.
            def watch():
                import time
                while resource.getrusage(resource.RUSAGE_SELF).ru_maxrss < memory:
                    time.sleep(0.05)
                os._exit(2)

            threading.Thread(target=watch, daemon=True).start()
        else:
            limit(resource.RLIMIT_AS, memory)

    # Reject attempts by optional decoders to launch external tools or connect out.
    def audit(event, args):
        if event.startswith("socket.") or event in {"subprocess.Popen", "os.system", "os.posix_spawn"}:
            raise PermissionError

    sys.addaudithook(audit)


def _worker(kind):
    _limit_worker()
    data = sys.stdin.buffer.read(MAX_BYTES + 1)
    if kind not in FORMATS.values() or not 0 < len(data) <= MAX_BYTES:
        raise _Invalid(_FAILURE)
    out = _Text()
    pages = None
    if kind == "pdf":
        pages = _pdf(data, out)
    elif kind in ("docx", "xlsx"):
        _office(data, kind, out)
    else:
        _plain(data, kind, out)
    return out.result(kind, pages)


def extract_document(filename: str, data: bytes) -> dict:
    """Keep uploads out of arguments, inherited settings, temp files and diagnostic logs."""
    if not isinstance(data, bytes) or not 0 < len(data) <= MAX_BYTES:
        raise ValueError("请选择非空文件，大小不能超过 25 MiB。")
    if (not isinstance(filename, str) or re.search(r'[/\\:\r\n\t]', filename)
            or _CONTROL.search(filename) or _HIDDEN.search(filename)):
        raise ValueError("文件名无效。")
    kind = FORMATS.get(Path(filename).suffix.lower())
    if not kind:
        raise ValueError("仅支持 PDF、DOCX、TXT、Markdown、CSV 和 XLSX 文件。")
    if not _BUSY.acquire(blocking=False):
        raise ValueError("有其他资料正在解析，请稍后再试。")
    try:
        completed = subprocess.run(
            [sys.executable, "-I", "-B", str(Path(__file__).resolve()), kind],
            input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env={},
            timeout=45, check=True,
        )
        result = json.loads(completed.stdout)
    except subprocess.TimeoutExpired:
        raise ValueError("文件解析超时，请拆分文件后重试。") from None
    except (OSError, subprocess.SubprocessError, ValueError):
        raise ValueError(_FAILURE) from None
    finally:
        _BUSY.release()
    if "error" in result:
        raise ValueError(result["error"])
    return result


if __name__ == "__main__":
    try:
        response = _worker(sys.argv[1])
    except _Invalid as error:
        response = {"error": str(error)}
    except Exception:
        response = {"error": _FAILURE}
    sys.stdout.buffer.write(json.dumps(response, ensure_ascii=False).encode("utf-8"))
