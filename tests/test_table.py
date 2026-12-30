"""Table importer contract. All payloads are generated in memory."""
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

from openpyxl import Workbook
import pytest

from fixin.analysis_errors import InvalidInput
from fixin.table import parse_table


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "gb18030"])
def test_text_units_and_encoding(encoding):
    data = "#时间 [ms]  电压 (mV)\r\n0   -0.23\n1  1e-5".encode(encoding)
    headers, rows, _ = parse_table(data, ".txt")
    assert headers == ["时间 [ms]", "电压 (mV)"]
    assert rows == [["0", "-0.23"], ["1", "1e-5"]]


@pytest.mark.parametrize(("suffix", "data"), [
    (".csv", b'"Time, s",V\r\n0,3\r\n1,4'),
    (".txt", b'Time, s\tV\n0\t3\n1\t4'),
    (".json", b'[{"Time, s":0,"V":3},{"V":4,"Time, s":1}]'),
    (".json", b'{"Time, s":[0,1],"V":[3,4]}'),
    (".json", b'[["Time, s","V"],[0,3],[1,4]]'),
])
def test_column_order_and_header(suffix, data):
    assert parse_table(data, suffix) == (["Time, s", "V"], [["0", "3"], ["1", "4"]], [])


def test_no_header_and_no_float_rounding():
    names, rows, warnings = parse_table(b'[0,1.0000000000000001,1e-5000]', ".json")
    assert warnings and names == ["C1"]
    assert rows == [["0"], ["1.0000000000000001"], ["1e-5000"]]


@pytest.mark.parametrize(("suffix", "data"), [
    (".csv", b'foo, foo\n0,1'),
    (".csv", b'foo,\n0,1'),
    (".csv", b'0,1\n1,2,3'),
    (".csv", b'0,1\n1,"2'),
    (".txt", b'0\x00,2'),
    (".csv", b"1,"*64+b"2"),
    (".csv", b"x\n"+b"x"*65537),
    (".json", b'[{"a":1,"a":2}]'),
    (".json", b'[{"a":1},{"b":2}]'),
    (".json", b'{"a":[1],"b":[1,2]}'),
    (".json", b'[1,[1]]'),
    (".json", b'[1,true]'),
    (".json", b'[[1,NaN]]'),
    (".json", b'[1,"\\udc00"]'),
    (".json", b'{"\\u202eV":[1,2]}'),
    (".xlsx", b'PK\x03\x04'),
])
def test_invalid_shapes_and_tokens(suffix, data):
    with pytest.raises(InvalidInput):
        parse_table(data, suffix)


def workbook(value):
    buf = BytesIO()
    doc = Workbook()
    doc.active.append(["时间", "电压"])
    doc.active.append([0, value])
    doc.create_sheet().append(["ignored"])
    doc.save(buf)
    return buf.getvalue()


def test_xlsx_reports_omitted_sheets_and_rejects_formulas():
    names, rows, warnings = parse_table(workbook(3), ".xlsx")
    assert names == ["时间", "电压"] and rows == [["0", "3"]]
    assert any("第一个工作表" in w for w in warnings)
    with pytest.raises(InvalidInput, match="公式"):
        parse_table(workbook("=A2+1"), ".xlsx")


@pytest.mark.parametrize(("path", "data"), [
    ("xl/workbook.xml", b'<!DOCTYPE x [<!ENTITY s "bad">]><x>&s;</x>'),
    ("xl/vbaProject.bin", b"unused"),
    ("xl/worksheets/sheet1.xml", b"0" * 500000),
    ("xl/worksheets/sheet1.xml", b'<sheet><row r="1000000000"/></sheet>'),
    ("xl/worksheets/sheet1.xml", b'<sheet><row><c r="ZXY1"/></row></sheet>'),
])
def test_xlsx_refuses_unsafe_inputs(path, data):
    buf = BytesIO()
    with ZipFile(BytesIO(workbook(3))) as src, ZipFile(buf, "w", ZIP_DEFLATED) as out:
        for key in src.namelist():
            if key != path:
                out.writestr(key, src.read(key))
        out.writestr(path, data)
    with pytest.raises(InvalidInput):
        parse_table(buf.getvalue(), ".xlsx")


def test_xlsx_shared_strings_and_sparse_columns():
    # Excel uses an index into a string table, unlike openpyxl's inline strings.
    data = BytesIO()
    sheet = (b'<worksheet><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
             b'<c r="B1" t="s"><v>1</v></c></row><row r="2">'
             b'<c r="B2"><v>12.5</v></c></row></sheetData></worksheet>')
    with ZipFile(BytesIO(workbook(3))) as src, ZipFile(data, "w") as out:
        for key in src.namelist():
            out.writestr(key, sheet if key.endswith("/sheet1.xml") else src.read(key))
        out.writestr("xl/sharedStrings.xml", b"<sst><si><t>x</t></si><si><t>y</t></si></sst>")
    names, rows, _ = parse_table(data.getvalue(), ".xlsx")
    assert names == ["x", "y"]
    assert rows == [[None, "12.5"]]


def test_xlsx_budget_counts_repeated_string_references():
    data = BytesIO()
    repeated = ''.join(f'<row r="{n}"><c r="A{n}" t="s"><v>0</v></c></row>'
                       for n in range(2, 5200))
    sheet = '<worksheet><row r="1"><c r="A1"><v>1</v></c></row>' + repeated + '</worksheet>'
    with ZipFile(BytesIO(workbook(3))) as src, ZipFile(data, "w") as out:
        for key in src.namelist():
            out.writestr(key, sheet if key.endswith("/sheet1.xml") else src.read(key))
        out.writestr("xl/sharedStrings.xml", "<sst><si><t>" + "1" * 4096 + "</t></si></sst>")
    with pytest.raises(InvalidInput, match="共享字符串"):
        parse_table(data.getvalue(), ".xlsx")
