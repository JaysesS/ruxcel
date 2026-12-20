"""Public behavior shared by the O19 control and O20 candidates."""

from datetime import UTC, date, datetime, time
from io import BytesIO
from pathlib import Path
from typing import Literal, override
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import pytest

import ruxcel


@pytest.mark.parametrize("zone", ["UTC", "Europe/Paris"])
def test_calendar_snapshot_preserves_timezone_and_subclass_fields(zone: str) -> None:
    class SpecialDay(date):
        @property
        @override
        def day(self) -> int:
            return 29

    day = date(2024, 2, 29)
    naive = datetime.combine(day, time(23, 30, 0, 123456))
    local = ZoneInfo(zone)
    ambiguous = datetime(2024, 11, 3, 1, 45, tzinfo=ZoneInfo("America/New_York"), fold=1)
    book = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
    sheet = book.add_worksheet("Dates")
    sheet.write_matrix("A1", [[day, naive, ambiguous, SpecialDay(2024, 2, 1)]] * 300)
    assert sheet.cell("A1").date == day
    book.commit()
    assert sheet.cell("B257").datetime == naive.replace(tzinfo=UTC).astimezone(local).replace(
        tzinfo=None
    )
    assert sheet.cell("C300").datetime == ambiguous.astimezone(local).replace(tzinfo=None)
    assert sheet.cell("D300").date == day
    restored = ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Dates")
    assert restored.cell("D300").date == day
    assert restored.cell("C300").datetime == sheet.cell("C300").datetime


def test_late_width_change_keeps_old_text_and_shared_boundaries() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Dense")
    rows = [[f"{i:04d}界{col:02d}" for col in range(32)] for i in range(530)]
    # A full block of 9-byte text crosses 64 KiB. Change width near the
    # end of the next block, then switch to a zero-byte stride.
    rows[511][-1] = "🙂"
    rows[512:] = [[""] * 32 for _ in range(18)]
    sheet.write_matrix("A1", rows)
    assert sheet.cell("AF256").value == rows[255][-1]
    book.commit()
    sheet.cell("B257").clear()
    sheet.write("C258", text="new")
    for view in (sheet, ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Dense")):
        assert view.cell("A1").value == rows[0][0]
        assert view.cell("AF256").value == rows[255][-1]
        assert view.cell("B257").type == ruxcel.CellType.EMPTY
        assert view.cell("C258").value == "new"
        assert view.cell("AE512").value == rows[511][-2]
        assert view.cell("AF512").value == "🙂"
        assert view.cell("A530").type == ruxcel.CellType.TEXT


def test_utf8_physical_offsets_at_byte_boundaries() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    parts = ["界" * 85, "A", "🙂" * 16319 + "abc", "Z", "", "é"]
    assert [len("".join(parts[:i]).encode()) for i in range(1, 5)] == [255, 256, 65535, 65536]
    sheet.write_matrix("A1", [parts, *[[str(i)] * 6 for i in range(200)]])
    book.commit()
    for view in (sheet, ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")):
        assert [view.cell(f"{col}1").value for col in "ABCDEF"] == parts


def test_inline_escaping_and_column_boundaries() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    text = ["", "simple!", " begin", "end ", "<&>", "_x000A_", "\r\n\t", "🙂", "\0"]
    rows = [[*(text if not i else [str(i)] * len(text)), f"j-{i}"] for i in range(150)]
    sheet.write_matrix("Y1", rows)
    sheet.write_matrix("ZZ1", rows)
    sheet.write_matrix("XEU1", rows)
    book.commit()
    with ZipFile(BytesIO(book.to_bytes())) as z:
        assert z.testzip() is None
        xml = z.read("xl/worksheets/sheet1.xml")
        assert b'xml:space="preserve"' in xml
        assert b"&lt;&amp;&gt;" in xml
        assert b"_x005F_x000A_" in xml
        assert b"_x000D_" in xml
    view = ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")
    for start, next_col, end in (("Y", "Z", "AH"), ("ZZ", "AAA", "AAI"), ("XEU", "XEV", "XFD")):
        assert view.cell(start + "1").type == ruxcel.CellType.TEXT
        assert view.cell(next_col + "1").value == "simple!"
        assert view.cell(end + "150").value == "j-149"


def test_exact_utc_and_non_utc_datetimes_use_the_workbook_zone() -> None:
    utc = datetime(2026, 8, 15, 23, 45, 59, 654321, tzinfo=UTC, fold=1)
    local = utc.astimezone(ZoneInfo("Asia/Kolkata"))
    for zone in ("UTC", "Asia/Kolkata"):
        book = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
        view = book.add_worksheet("Dates")
        view.write_matrix("A1", [[utc, local, utc.replace(tzinfo=None)] for _ in range(512)])
        book.commit()
        expected = utc.astimezone(ZoneInfo(zone)).replace(tzinfo=None)
        assert [view.cell(f"{col}512").datetime for col in "ABC"] == [expected] * 3
        assert (
            ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Dates").cell("B1").datetime
            == expected
        )


def test_empty_text_and_reuse_across_edits() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Dense")
    rows = [["", "界", "界", "", "", "abc", None] for _ in range(600)]
    sheet.write_matrix("A1", rows)
    sheet.cell("D256").clear()
    sheet.write("E257", text="new")
    sheet.write("C258", text="")
    book.commit()
    for view in (sheet, ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Dense")):
        for pos in ("A1", "C258", "E256", "D600"):
            assert view.cell(pos).type == ruxcel.CellType.TEXT
            assert view.cell(pos).value == ""
        assert view.cell("D256").type == ruxcel.CellType.EMPTY
        assert view.cell("G600").type == ruxcel.CellType.EMPTY
        assert view.cell("E257").value == "new"
        assert view.cell("C600").value == "界"


def test_formula_scan_decision_is_per_sheet() -> None:
    book = ruxcel.Workbook.new()
    book.add_worksheet("Plain").write_matrix("A1", [[i] for i in range(1100)])
    sheet = book.add_worksheet("Expressions")
    sheet.write_matrix("A1", [[i] for i in range(1100)])
    sheet.write("A1101", formula=ruxcel.Formula("=A1+1", cached_value=1))
    payload = book.to_bytes()
    for opened in (
        ruxcel.Workbook.open_read_bytes(payload),
        ruxcel.Workbook.open_edit_bytes(payload),
    ):
        assert opened.worksheet("Plain").cell("A1100").number == 1099
        assert opened.worksheet("Expressions").cell("A1101").type == ruxcel.CellType.FORMULA
        assert opened.worksheet("Expressions").cell("A1101").value == "=A1+1"


def test_repeated_rows_shift_dense_suffix_and_leave_other_copies_alone() -> None:
    book = ruxcel.Workbook.new()
    data = book.add_worksheet("Data")
    data.write_matrix("A1", [[i, "界"] for i in range(600)])
    report = book.add_worksheet("Report")
    report.write_matrix("A4", [[i, str(i)] for i in range(600)])
    report.write_matrix("A1", [["{{#items}}"], ["{{ item.name }}"], ["{{/items}}"]])
    text = book.add_worksheet("Text")
    text.write_matrix("A1", [["{{ root.title }}", "tail"] for _ in range(600)])
    template = ruxcel.Template.compile(book)
    first = template.render({"items": [{"name": "a"}], "title": "first"})
    second = template.render({"items": [], "title": "second"})
    first.worksheet("Data").range("A256:B257").clear()
    assert book.worksheet("Data").cell("B257").value == "界"
    for result, end, title in ((first, 601, "first"), (second, 600, "second")):
        for copy in (result, ruxcel.Workbook.open_read_bytes(result.to_bytes())):
            assert copy.worksheet("Report").cell(f"B{end}").value == "599"
            assert copy.worksheet("Text").cell("A512").value == title
            expected = "" if result is first else "界"
            assert copy.worksheet("Data").cell("B257").value == expected


@pytest.mark.parametrize("at", [1, 256, 257, 513, 768])
@pytest.mark.parametrize("source", ["above", "below"])
def test_dense_insert_moves_old_values_and_inherits_date(
    at: int, source: Literal["above", "below"]
) -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    day = date(2026, 12, 20)
    sheet.write_matrix("A1", [[i, day, "tail"] for i in range(800)])
    sheet.write("C799", text="override")
    book.commit()
    sheet.insert_rows(at, count=2, format_from=source)
    book.commit()
    for copy in (sheet, ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")):
        assert copy.cell(f"A{at}").value == ""
        assert copy.cell(f"A{at + 2}").number == at - 1
        assert copy.cell(f"B{at + 2}").date == day
        if at > 1 or source == "below":
            assert (
                copy.cell(f"B{at}").style.number_format
                == copy.cell(f"B{at + 2}").style.number_format
            )
        assert copy.cell("C801").value == "override"


def test_dense_insert_checks_bounds_after_partial_clear() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("A1047977", [[i, str(i)] for i in range(600)])
    book.commit()
    with pytest.raises(ValueError, match="bounds"):
        sheet.insert_rows(3)
    assert sheet.cell("B1048576").value == "599"
    sheet.range("A1048576:B1048576").clear()
    book.commit()
    sheet.insert_rows(3)
    assert sheet.cell("B1048576").value == "598"


def test_export_results_are_independent_across_failures_and_release(tmp_path: Path) -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("A1", [[i, str(i)] for i in range(4096)])
    original = book.to_bytes()
    assert type(original) is bytes
    frozen = memoryview(original).tobytes()
    sheet.write("A1", text="a" * 32768)
    with pytest.raises(ValueError, match="32,767"):
        book.to_bytes()
    sheet.write("A1", number=12)
    path = tmp_path / "direct.xlsx"
    book.save(path)
    assert ruxcel.Workbook.open_read(path).worksheet("Data").cell("A1").number == 12
    for i in range(3):
        sheet.write("A1", number=i + 1)
        result = book.to_bytes()
        assert ruxcel.Workbook.open_read_bytes(result).worksheet("Data").cell("A1").number == i + 1
        del result
    del sheet, book
    assert original == frozen
    assert ruxcel.Workbook.open_read_bytes(original).worksheet("Data").cell("A1").number == 0
    with ZipFile(BytesIO(original)) as archive:
        assert archive.testzip() is None


@pytest.mark.parametrize("kind", ["numeric", "repeated", "unique"])
@pytest.mark.parametrize("insert", [True, False])
def test_formula_export_layout_and_cache(kind: str, insert: bool) -> None:
    book = ruxcel.Workbook.new()
    data = book.add_worksheet("Dense")
    if kind == "numeric":
        data.write_matrix("A1", [[i] for i in range(2048)])
    else:
        data.write_matrix("A1", [[str(i if kind == "unique" else i % 64)] for i in range(2048)])
    target = book.add_worksheet("Target")
    target.write("A1", formula=ruxcel.Formula("=1+1", cached_value=2))
    book.commit()
    if insert:
        target.insert_rows(1, count=2)
    raw = book.to_bytes()
    with ZipFile(BytesIO(raw)) as archive:
        assert archive.testzip() is None
        assert (b" spans=" in archive.read("xl/worksheets/sheet1.xml")) == (kind != "unique")
        assert b"<f>1+1</f><v>2</v>" in archive.read("xl/worksheets/sheet2.xml")
    opened = ruxcel.Workbook.open_edit_bytes(raw)
    assert opened.worksheet("Dense").cell("A2048").value == ("63" if kind == "repeated" else "2047")
    assert opened.worksheet("Target").cell("A3" if insert else "A1").value == "=1+1"


def test_dense_with_formulas_preserves_cache_and_array_metadata() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("A1", [[i, "界", str(i)] for i in range(512)])
    book.add_worksheet("Text").write_matrix("A1", [[f"id-{i}"] for i in range(1024)])
    sheet.write("C256", formula=ruxcel.Formula('=A256&"yes"', cached_value="yes"))
    sheet.write("D512", formula=ruxcel.Formula("=A512+1", cached_value=512))
    sheet.write("D511", formula="=A511+1")
    sheet.write("A1", formula=ruxcel.Formula("=1<2", cached_value=True))
    for extra in (False, True):
        if extra:
            sheet.write("E1", formula="=FILTER(A2:A3,A2:A3>0)")
        out = book.to_bytes()
        with ZipFile(BytesIO(out)) as z:
            xml = z.read("xl/worksheets/sheet1.xml")
            assert b' t="str"><f>A256&amp;"yes"</f><v>yes</v>' in xml
            assert b"<f>A512+1</f><v>512</v>" in xml
            assert b"<f>A511+1</f></c>" in xml
            assert b' t="b"><f>1&lt;2</f><v>1</v>' in xml
            if extra:
                assert b"_xlfn." in xml
                assert b' t="array"' in xml
        reopened = ruxcel.Workbook.open_edit_bytes(out)
        assert reopened.worksheet("Data").cell("D512").value == "=A512+1"
        assert reopened.worksheet("Data").cell("C257").value == "256"


def test_patch_existing_cells_preserves_xml_attributes_and_fallback() -> None:
    initial = ruxcel.Workbook.new()
    data = initial.add_worksheet("Data")
    data.write_matrix("A1", [[i, i + 1, i + 2] for i in range(32)])
    initial.add_worksheet("Other").write("A1", text="other")
    source = BytesIO()
    with ZipFile(BytesIO(initial.to_bytes())) as prev, ZipFile(source, "w") as new:
        for info in prev.infolist():
            part = prev.read(info)
            if info.filename == "xl/worksheets/sheet1.xml":
                assert b'<c r="B2"' in part
                part = part.replace(b'<c r="B2"', b'<c r="B2" xmlns:q="urn:test" q:keep="a&amp;b"')
            new.writestr(info, part)
    book = ruxcel.Workbook.open_edit_bytes(source.getvalue())
    sheet = book.worksheet("Data")
    for row in (32, 2, 15, 1, 23):
        sheet.write(f"B{row}", text=f"row <{row}>")
    sheet.write("A1", formula=ruxcel.Formula("=1+1", cached_value=2))
    sheet.write("A15", number=87, style=ruxcel.Style(number_format="0.00"))
    sheet.write("C15", blank=True)
    for added in (False, True):
        if added:
            sheet.write("B65", number=44)
        result = book.to_bytes()
        with ZipFile(BytesIO(result)) as z:
            assert z.testzip() is None
            xml = z.read("xl/worksheets/sheet1.xml")
            assert b'xmlns:q="urn:test"' in xml
            assert b'q:keep="a&amp;b"' in xml
            assert b"<f>1+1</f><v>2</v>" in xml
        restored = ruxcel.Workbook.open_read_bytes(result)
        assert restored.worksheet("Other").cell("A1").value == "other"
        view = restored.worksheet("Data")
        for row in range(1, 33):
            expected = f"row <{row}>" if row in (32, 2, 15, 1, 23) else str(row)
            assert view.cell(f"B{row}").value == expected
        assert view.cell("C15").type == ruxcel.CellType.EMPTY
        assert view.cell("A15").style.number_format == "0.00"
        if added:
            assert view.cell("B65").number == 44


def test_scalar_export_addresses_at_excel_limits() -> None:
    book = ruxcel.Workbook.new()
    data = book.add_worksheet("Data")
    data.write_matrix("A1", [[i] for i in range(1024)])
    for col in ("Z", "AA", "ZZ", "AAA", "XFD"):
        data.write(f"{col}2", number=42)
    book.add_worksheet("Bottom").write_matrix("A1047553", [[i] for i in range(1024)])
    with ZipFile(BytesIO(book.to_bytes())) as z:
        assert z.testzip() is None
        xml = z.read("xl/worksheets/sheet1.xml")
        assert b'<c r="A1"><v>0</v></c>' in xml
        for col in ("Z", "AA", "ZZ", "AAA", "XFD"):
            assert f'<c r="{col}2" s="1"><v>42</v></c>'.encode() in xml
        assert b'<c r="A1048576"><v>1023</v></c>' in z.read("xl/worksheets/sheet2.xml")


@pytest.mark.parametrize("stored", [False, True])
def test_link_relationships_after_noop_then_replacement(stored: bool) -> None:
    from zipfile import ZIP_DEFLATED, ZIP_STORED

    source = ruxcel.Workbook.new()
    for name in ("Keep", "Edit"):
        sheet = source.add_worksheet(name)
        sheet.write_matrix("A1", [[i, "long repeated text"] for i in range(128)])
        sheet.write("C2", link="https://example.com/first")
        sheet.write("C3", link="https://example.com/second")
    raw = BytesIO()
    part = "xl/worksheets/sheet1.xml"
    other = "xl/worksheets/sheet2.xml"
    rels = "xl/worksheets/_rels/sheet2.xml.rels"
    with ZipFile(BytesIO(source.to_bytes())) as before, ZipFile(raw, "w") as archive:
        for path in before.namelist():
            content = before.read(path)
            if path in (part, other):
                content = b"\xef\xbb\xbf" + content
            archive.writestr(path, content, compress_type=ZIP_STORED if stored else ZIP_DEFLATED)
    edited = ruxcel.Workbook.open_edit_bytes(raw.getvalue())
    first = edited.to_bytes()
    edited.worksheet("Edit").write("C2", number=4)
    for payload in (edited.to_bytes(), edited.to_bytes()):
        with ZipFile(BytesIO(first)) as initial, ZipFile(BytesIO(payload)) as saved:
            assert saved.testzip() is None
            assert initial.read(part) == saved.read(part)
            assert saved.read(part).startswith(b"\xef\xbb\xbf")
            assert saved.read(other).startswith(b"\xef\xbb\xbf")
            assert b"example.com/first" in initial.read(rels)
            assert b"example.com/first" not in saved.read(rels)
            assert b"example.com/second" in saved.read(rels)
        reopened = ruxcel.Workbook.open_read_bytes(payload)
        assert reopened.worksheet("Keep").cell("C2").link.url == "https://example.com/first"
        assert reopened.worksheet("Edit").cell("C2").number == 4
        assert reopened.worksheet("Edit").cell("C3").link.url == "https://example.com/second"
