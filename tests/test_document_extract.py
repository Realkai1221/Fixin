"""Public extraction contract. All inputs are generated here, without user documents."""
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

from openpyxl import Workbook
from pypdf import PdfWriter
from pypdf.annotations import Link
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject, NumberObject
import pytest

from fixin import document_extract as docs


def extract(name, data, fmt, *, original=True):
    result = docs.extract_document(name, data)
    assert result["format"] == fmt
    assert result["original_available"] is original
    assert isinstance(result["notice"], str)
    assert isinstance(result["truncated"], bool)
    assert len(result["text"]) <= docs.MAX_CHARS
    if fmt != "pdf":
        assert result.get("pages") is None
    return result


def reject(name, data):
    with pytest.raises(ValueError) as exc:
        docs.extract_document(name, data)
    assert str(exc.value) and "private-sentinel" not in str(exc.value)


@pytest.mark.parametrize("suffix,encoding", [
    ("TXT", "utf-8-sig"), ("md", "utf-8"), ("markdown", "gb18030"), ("csv", "utf-16"),
])
def test_text_preserves_measurements(suffix, encoding):
    data = '时刻,电压\r\n0,"-2.50 mV"'
    fmt = "md" if suffix == "markdown" else suffix.lower()
    result = extract(f"仪器记录.{suffix}", data.encode(encoding), fmt)
    assert result["text"] == data.replace("\r\n", "\n") and not result["truncated"]


def test_text_truncation_and_size_limit():
    result = extract("notes.txt", ("测" * (docs.MAX_CHARS + 4)).encode(), "txt")
    assert result["truncated"] and result["notice"]
    assert result["text"] == "测" * docs.MAX_CHARS
    reject("notes.txt", b"x" * (docs.MAX_BYTES + 1))


@pytest.mark.parametrize("formula", [b"=A1+1", b' " =SUM(A1:A4)"', b"+SUM(A1:A4)"])
def test_csv_formulas_must_be_converted_to_values(formula):
    reject("report.csv", b"run,volts\r\nprivate-sentinel," + formula)


@pytest.mark.parametrize("name,data", [
    ("../private-sentinel.txt", b"x"), (r"dir\private-sentinel.txt", b"x"),
    ("private-sentinel.exe", b"x"), ("empty.txt", b""), ("empty.md", b" \t\n"),
    ("hidden.txt", "\u200b\u202e".encode()),
    ("report.csv", b"x\x00y"), ("private-sentinel.pdf", b"%PDF-1.5\nprivate-sentinel"),
    ("private-sentinel.xlsx", b"PK\x03\x04private-sentinel"), ("fake.docx", b"just text"),
])
def test_invalid_uploads_do_not_disclose_contents(name, data):
    reject(name, data)


def word(field="PAGE", **extra):
    files = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Target="word/document.xml" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"/></Relationships>',
        "word/document.xml": '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            '<w:body><w:p><w:r><w:t>探头</w:t></w:r><w:r><w:t>倍率</w:t></w:r>'
            '<w:r><w:rPr><w:vanish/></w:rPr><w:t>private-sentinel</w:t></w:r></w:p>'
            '<w:p><w:r><w:fldChar w:fldCharType="begin"/></w:r>'
            f'<w:r><w:instrText>{field[:2]}</w:instrText></w:r><w:r><w:instrText>{field[2:]}</w:instrText></w:r>'
            '<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>'
            '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>10X</w:t></w:r></w:p></w:tc></w:tr></w:tbl></w:body></w:document>',
    }
    buf = BytesIO()
    with ZipFile(buf, "w") as archive:
        for path, content in (files | extra).items():
            archive.writestr(path, content)
    return buf.getvalue()


def spreadsheet(hidden_value):
    book = Workbook()
    book.active.append(["频率", "增益"])
    book.active.append([1000, -0.125, "private-sentinel", None, "Hz"])
    book.active.append(["private-sentinel"])
    book.active.row_dimensions[3].hidden = True
    book.active.column_dimensions["C"].hidden = True
    book.active.auto_filter.ref = "A1:B2"
    book.active.print_area = "A1:B2"
    sheet = book.create_sheet()
    sheet.append([hidden_value])
    sheet.sheet_state = "hidden"
    buf = BytesIO()
    book.save(buf)
    return buf.getvalue()


def test_office_extracts_plain_text_only():
    text = extract("probe.docx", word(), "docx")["text"]
    assert "探头倍率" in text and "10X" in text and "<w:" not in text and "private-sentinel" not in text
    data = spreadsheet("private-sentinel")
    text = extract("gain.xlsx", data, "xlsx")["text"]
    assert "频率" in text and "-0.125\t\t\tHz" in text and "private-sentinel" not in text
    reject("gain.docx", data)
    reject("probe.xlsx", word())
    reject("hidden.xlsx", spreadsheet("=A1+1"))
    reject("linked.docx", word("INCLUDETEXT private-sentinel"))


@pytest.mark.parametrize("path,body", [
    ("word/vbaProject.bin", b"private-sentinel"),
    ("word/embeddings/oleObject1.bin", b"private-sentinel"),
    ("word/document.xml", '<!DOCTYPE r [<!ENTITY s "private-sentinel">]><r>&s;</r>'),
    ("word/_rels/document.xml.rels",
     '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
     '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"'
     ' TargetMode="External" Target="https://private-sentinel.invalid/"/></Relationships>'),
])
def test_unsafe_office_content(path, body):
    reject("report.docx", word(**{path: body}))


def pdf_dict(**items):
    return DictionaryObject({NameObject("/" + key): NameObject("/" + v) if isinstance(v, str) else v
                             for key, v in items.items()})


def pdf(mode="text", *, attachment=False):
    writer = PdfWriter()
    if mode == "mixed":
        writer.add_blank_page(612, 792)
    page = writer.add_blank_page(612, 792)
    content = DecodedStreamObject()
    font = pdf_dict(Type="Font", Subtype="Type1", BaseFont="Helvetica")
    page[NameObject("/Resources")] = pdf_dict(Font=pdf_dict(F1=font))
    content.set_data(b"BT /F1 12 Tf 48 720 Td (Scope 2 Vpp) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    if attachment:
        writer.add_attachment("private-sentinel.txt", b"private-sentinel")
    if mode == "blank":
        content.set_data(b"")
    elif mode == "scan":
        image = DecodedStreamObject()
        image.update(pdf_dict(Type="XObject", Subtype="Image", Width=NumberObject(5120),
                              Height=NumberObject(3072), ColorSpace="DeviceGray", BitsPerComponent=NumberObject(8)))
        image.set_data(b"\xff" * (5120 * 3072))
        page[NameObject("/Resources")] = pdf_dict(XObject=pdf_dict(Im=writer._add_object(image)))
        content.set_data(b"q 512 0 0 307 0 0 cm /Im Do Q")
    elif mode in ("text", "mixed", "unsafe-uri"):
        url = "file:///private-sentinel" if mode == "unsafe-uri" else "https://example.invalid/"
        writer.add_annotation(page, Link(rect=(30, 40, 50, 60), url=url))
    elif mode == "encrypted":
        writer.encrypt("private-sentinel")
    elif mode in ("limit", "long"):
        count = docs.MAX_PAGES if mode == "limit" else docs.MAX_PAGES + 1
        for _ in range(1, count):
            writer.add_blank_page(612, 792)
    else:
        writer.root_object[NameObject("/OpenAction")] = pdf_dict(S=mode)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def test_pdf_page_text_and_scan_notice():
    result = extract("manual.pdf", pdf(), "pdf")
    assert result["pages"] == 1 and "第 1 页" in result["text"] and "Scope 2 Vpp" in result["text"]
    assert "example.invalid" not in result["text"]
    reject("renamed.txt", pdf())
    scan = pdf("scan")
    assert 15 * 1024**2 < len(scan) <= docs.MAX_BYTES
    result = extract("scan.pdf", scan, "pdf")
    assert result["pages"] == 1 and not result["text"] and result["notice"]


def test_mixed_pdf_preserves_original_page_numbers():
    result = extract("mixed.pdf", pdf("mixed"), "pdf")
    assert result["pages"] == 2 and result["notice"] and not result["truncated"]
    assert "第 2 页" in result["text"] and "第 1 页" not in result["text"]


def test_pdf_at_page_limit():
    result = extract("manual.pdf", pdf("limit"), "pdf")
    assert result["pages"] == docs.MAX_PAGES and "Scope 2 Vpp" in result["text"]


def test_pdf_attachment_allows_only_readable_body_text():
    result = extract("manual.pdf", pdf(attachment=True), "pdf", original=False)
    assert "Scope 2 Vpp" in result["text"] and "private-sentinel" not in str(result)
    assert "附件" in result["notice"] and "原件未归档" in result["notice"]


@pytest.mark.parametrize("mode", ["blank", "JavaScript", "GoToR", "unsafe-uri"])
def test_pdf_attachment_requires_passive_nonblank_body(mode):
    reject("private-sentinel.pdf", pdf(mode, attachment=True))


@pytest.mark.parametrize("mode", [
    "encrypted", "long", "JavaScript", "Launch", "GoToR", "SubmitForm", "unsafe-uri",
])
def test_reject_active_encrypted_or_too_long_pdf(mode):
    reject("private-sentinel.pdf", pdf(mode))


def test_worker_keeps_upload_private_even_on_timeout(monkeypatch):
    data = b"private-sentinel"

    def expire(command, **kwargs):
        assert command == [sys.executable, "-I", "-B", str(Path(docs.__file__).resolve()), "txt"]
        assert kwargs["input"] == data and kwargs["env"] == {}
        assert kwargs["stderr"] == subprocess.DEVNULL and kwargs["stdout"] == subprocess.PIPE
        raise subprocess.TimeoutExpired(command, kwargs["timeout"], output=data, stderr=data)

    monkeypatch.setattr(subprocess, "run", expire)
    with pytest.raises(ValueError, match="超时") as exc:
        docs.extract_document("private-sentinel.txt", data)
    assert "private-sentinel" not in str(exc.value)
