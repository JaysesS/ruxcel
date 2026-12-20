from collections.abc import Iterator
from datetime import date, datetime, time
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

import pytest
from workbook import assert_package_relationships

import ruxcel


def test_scalar_export_preserves_snapshot_styles_and_sparse_sheets(tmp_path: Path) -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    book.add_worksheet("Empty")
    other = book.add_worksheet("Other")
    repeat = "  &東京_x0041_\r "
    day = date(2024, 2, 29)
    stamp = datetime.combine(day, time(22, 30, 45))
    rows: list[list[str | int | date | None]] = [
        [repeat, f"{i:06}", None, "", True, 1, day, stamp, "=1+2", "https://example.org"]
        for i in range(200)
    ]
    sheet.write_matrix("A1", rows)
    rows[0][0] = "changed"
    sheet.write_matrix("B2", [["\x01_x0041_🐍"]])
    other.write("AZ207", text=repeat)
    sheet.cell("G1").patch_style(
        ruxcel.Style(border=ruxcel.Border(left=ruxcel.BorderSide(style="thin")))
    )
    template = ruxcel.Template.compile(book)
    data = book.to_bytes()
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        assert archive.testzip() is None
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        cells = {c.attrib["r"]: c for c in xml.iterfind(".//{*}c")}
        assert cells["A1"].get("t") == "s"
        assert cells["B1"].get("t") == "inlineStr"
        assert "C1" not in cells
        strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        assert int(strings.attrib["count"]) == 601
        assert int(strings.attrib["uniqueCount"]) == 3
        assert len(strings.findall("{*}si")) == 3

    sheet.write("A1", text="updated")
    path = tmp_path / "report.xlsx"
    book.save(path)
    assert ruxcel.Workbook.open_read(path).worksheet("Data").cell("A1").value == "updated"
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Other").write("A2", number=3)
    for payload in (data, edited.to_bytes(), template.render({}).to_bytes()):
        reopened = ruxcel.Workbook.open_read_bytes(payload)
        assert reopened.worksheet("Other").cell("AZ207").value == repeat
        assert reopened.worksheet("Empty").cell("A1").type == ruxcel.CellType.EMPTY
        read = reopened.worksheet("Data")
        assert read.cell("A1").value == repeat
        assert read.cell("B1").value == "000000"
        assert read.cell("B2").value == "\x01_x0041_🐍"
        assert read.cell("C1").type == ruxcel.CellType.EMPTY
        assert read.cell("D1").type == ruxcel.CellType.TEXT
        assert read.cell("D1").value == ""
        assert read.cell("E1").boolean is True
        assert read.cell("F1").number == 1
        assert read.cell("G1").date == day
        assert read.cell("H1").datetime == stamp
        assert read.cell("I1").value == "=1+2"
        assert read.cell("J1").type == ruxcel.CellType.TEXT
        for address, expected in (("G1", "thin"), ("G2", None)):
            border = read.cell(address).style.border
            assert border is not None
            assert border.left is not None
            assert border.left.style == expected


def test_unique_export_retries_after_invalid_value(tmp_path: Path) -> None:
    path = tmp_path / "preserve.xlsx"
    path.write_bytes(b"original")
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("B3", [[f"{i:06}"] for i in range(1200)])
    sheet.write("B4", text="x" * 32768)
    with pytest.raises(ValueError, match="32,767"):
        book.save(path)
    assert path.read_bytes() == b"original"
    sheet.write("B4", text="ok")
    book.save(path)
    with ZipFile(path) as archive:
        assert "xl/sharedStrings.xml" not in archive.namelist()
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        dimension = xml.find("{*}dimension")
        assert dimension is not None
        assert dimension.get("ref") == "B3:B1202"
    assert_package_relationships(path.read_bytes())
    read = ruxcel.Workbook.open_read(path).worksheet("Data")
    assert read.cell("B4").value == "ok"
    assert read.cell("B1202").value == "001199"


def test_block_edits_survive_commit_and_repeated_saves(tmp_path: Path) -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    other = book.add_worksheet("Other")
    day = date(2025, 3, 5)
    stamp = datetime.combine(date(2026, 5, 1), time(10, 15, 27))
    rows: list[list[int | str | date | None]] = [
        [i, day, stamp, "", None, f"row-{i}"] for i in range(1100)
    ]
    sheet.range("C3:C4").set_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    sheet.write_matrix("B3", rows)
    rows[0][0] = -1
    assert sheet.cell("B3").number == 0
    font = sheet.cell("C3").style.font
    assert font is not None
    assert font.bold
    assert sheet.cell("C3").date == day
    book.commit()
    assert sheet.cell("B3").number == 0
    assert sheet.cell("B1102").number == 1099
    other.write_matrix("D7", [[i, i + 1] for i in range(700)])
    sheet.write("B3", number=17)
    sheet.write_matrix("B258", [[7, day], [8, None], [9, day]])
    sheet.range("C258:D260").patch_style(ruxcel.Style(font=ruxcel.Font(italic=True)))
    sheet.range("B259:C260").clear()
    sheet.write_matrix("B260", [[42, ""]])
    sheet.write_column("G514", ["first", "last"])
    sheet.fill_range("G515:G516", "fill")
    sheet.cell("D259").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    assert sheet.cell("C260").style.number_format == "General"
    assert sheet.cell("D259").datetime == stamp
    data = book.to_bytes()
    path = tmp_path / "blocks.xlsx"
    book.save(path)
    with pytest.raises(ValueError, match="commit"):
        sheet.insert_rows(3)
    book.commit()
    book.save(path)
    for payload in (data, path.read_bytes(), book.to_bytes()):
        assert_package_relationships(payload)
        reopened = ruxcel.Workbook.open_read_bytes(payload)
        read = reopened.worksheet("Data")
        assert read.cell("B3").number == 17
        assert read.cell("C3").date == day
        font = read.cell("C3").style.font
        assert font is not None
        assert font.bold
        assert read.cell("B258").number == 7
        assert read.cell("C258").date == day
        font = read.cell("C258").style.font
        assert font is not None
        assert font.italic
        assert read.cell("C259").type == ruxcel.CellType.EMPTY
        font = read.cell("D259").style.font
        assert font is not None
        assert font.italic
        assert font.bold
        assert read.cell("D259").datetime == stamp
        assert read.cell("B260").number == 42
        assert read.cell("C260").type == ruxcel.CellType.TEXT
        assert read.cell("E260").type == ruxcel.CellType.TEXT
        assert read.cell("F260").type == ruxcel.CellType.EMPTY
        assert read.cell("G514").value == "first"
        assert read.cell("G515").value == "fill"
        assert reopened.worksheet("Other").cell("D706").number == 699


def test_block_iterator_failure_and_late_formula() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write("A1", text="before")
    book.commit()

    def source() -> Iterator[list[int]]:
        for i in range(1200):
            yield [i, True]
        raise RuntimeError("late failure")

    with pytest.raises(RuntimeError, match="late failure"):
        sheet.write_matrix("A1", source())
    with pytest.raises(ValueError, match="rectangular"):
        sheet.write_matrix("A1", iter([[i, True] for i in range(1200)] + [[1]]))
    assert sheet.cell("A1").value == "before"
    assert sheet.cell("B1200").type == ruxcel.CellType.EMPTY
    sheet.insert_rows(2)
    sheet.write_matrix("A1", ([i, True] for i in range(1200)))
    sheet.write_matrix(
        "C1", iter([[i] for i in range(1200)] + [[ruxcel.Formula("=A3", cached_value=2)]])
    )
    sheet.write("B1", link="https://example.org")
    book.commit()
    sheet.insert_rows(2)
    read = ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")
    assert read.cell("A1201").number == 1199
    assert read.cell("B1").type == ruxcel.CellType.LINK
    assert read.cell("C1202").formula.expression == "=A4"
    assert read.cell("C1202").formula.cached_value == 2


def test_block_template_table_and_merge_are_independent() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    rows: list[list[int | str]] = [[i, "{{ root.label }}"] for i in range(700)]
    sheet.write_matrix("B2", [["Key", "Value"], *rows])
    template = ruxcel.Template.compile(book)
    sheet.write("C3", text="original")
    book.commit()
    sheet.add_table("B2:C702", ruxcel.TableSpec(name="Report", header_first_row=True))
    one = template.render({"label": "first"})
    two = template.render({"label": "second"})
    one.worksheet("Data").merge("B3:C3")
    for value, wb in (("original", book), ("", one), ("second", two)):
        read = ruxcel.Workbook.open_read_bytes(wb.to_bytes()).worksheet("Data")
        assert read.cell("C3").value == value
        assert read.cell("B702").number == 699
    assert one.worksheet("Data").cell("C702").value == "first"


def test_late_shared_text_and_block_validation(tmp_path: Path) -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("C1", [[str(i)] for i in range(5000)] + [["late"]] * 20 + [["x" * 32768]])
    path = tmp_path / "invalid.xlsx"
    path.write_bytes(b"old")
    with pytest.raises(ValueError, match="C5021"):
        book.save(path)
    assert path.read_bytes() == b"old"
    sheet.cell("C5021").clear()
    with ZipFile(BytesIO(book.to_bytes())) as archive:
        strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
        assert strings.get("count") == "20"
        assert strings.get("uniqueCount") == "1"
        assert "late" in "".join(strings.itertext())


def test_block_overwrites_clear_and_typed_styles() -> None:
    book = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(number="0.00"))
    sheet = book.add_worksheet("Data")
    sheet.write("C2", formula=ruxcel.Formula("=3", cached_value=3))
    sheet.write("B2", number=1, style=ruxcel.Style(number_format="0%"))
    sheet.write_matrix("B2", [[i, date(2024, 1, 1)] for i in range(1200)])
    assert sheet.cell("B2").style.number_format == "0%"
    assert sheet.cell("B3").style.number_format == "0.00"
    assert sheet.cell("C2").type == ruxcel.CellType.DATE
    sheet.write("C2", blank=True)
    sheet.write_matrix("B258", [[None, "override"] for _ in range(600)])
    assert sheet.cell("C258").style.number_format == "yyyy-mm-dd"
    sheet.cell("C259").clear()
    sheet.cell("C259").set_style(ruxcel.Style(number_format="0.000"))
    sheet.write("C260", text="updated")
    book.commit()
    assert sheet.cell("C260").style.number_format == "yyyy-mm-dd"
    read = ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")
    assert read.cell("C2").type == ruxcel.CellType.EMPTY
    assert read.cell("C2").style.number_format == "yyyy-mm-dd"
    assert read.cell("B258").type == ruxcel.CellType.EMPTY
    assert read.cell("C258").value == "override"
    assert read.cell("C259").style.number_format == "0.000"
    assert read.cell("C260").value == "updated"
    sheet.clear()
    sheet.write_matrix("A1", [["new"]])
    read = ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")
    assert read.cell("A1").value == "new"
    assert read.cell("C1201").type == ruxcel.CellType.EMPTY


def test_block_native_buffer_and_failed_write_at_edge() -> None:
    from array import array

    source = array("i", range(4096))
    view = memoryview(source).cast("B").cast("i", shape=(1024, 4))
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    sheet.write_matrix("XFA1047553", view)
    source[4095] = 0
    assert sheet.cell("XFD1048576").number == 4095
    with pytest.raises(ValueError, match="bounds"):
        sheet.write_matrix("XFA1047554", view)
    book.commit()
    with pytest.raises(ValueError, match="bounds"):
        sheet.insert_rows(3)
    assert sheet.cell("XFD1048576").number == 4095


def test_dense_text_variation_and_clears_across_blocks(tmp_path: Path) -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    vocabulary = [f"東京 {i:04d} " for i in range(73)]
    rows = [[vocabulary[(i * 13 + j) % len(vocabulary)] for j in range(13)] for i in range(800)]
    rows[255][-1] = "🙂" * 32767
    rows[256][0] = ""
    rows[511][-1] = "東京 0000!"
    rows[-1][-1] = "different"
    sheet.write_matrix("A1", iter(rows))
    rows[0][0] = "changed"
    for _ in range(2):
        assert sheet.cell("A1").value == vocabulary[0]
        assert sheet.cell("G401").value == rows[400][6]
        assert sheet.cell("M800").value == "different"
        assert sheet.cell("M256").value == "🙂" * 32767
        assert sheet.cell("A257").type == ruxcel.CellType.TEXT
        book.commit()
    sheet.range("B256:L257").clear()
    sheet.range("A513:M768").clear()
    sheet.write_matrix("B256", [["", None], ["replaced", vocabulary[1]]])
    sheet.write_matrix("A513", [[str(i)] * 13 for i in range(256)])
    path = tmp_path / "edited.xlsx"
    book.save(path)
    edited = ruxcel.Workbook.open_edit(path)
    edited.worksheet("Data").write("M800", text="again")
    for source, last in ((book, "different"), (edited, "again")):
        read = ruxcel.Workbook.open_read_bytes(source.to_bytes()).worksheet("Data")
        assert read.cell("A1").value == vocabulary[0]
        assert read.cell("B256").type == ruxcel.CellType.TEXT
        assert read.cell("C256").type == ruxcel.CellType.EMPTY
        assert read.cell("L257").type == ruxcel.CellType.EMPTY
        assert read.cell("M256").value == "🙂" * 32767
        assert read.cell("M512").value == "東京 0000!"
        assert read.cell("M513").value == "0"
        assert read.cell("M768").value == "255"
        assert read.cell("M800").value == last


def test_dense_numbers_late_type_and_iterator_rollback() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    rows: list[list[int | float | str | None]] = [[i, i + 0.125, -i, 0] for i in range(1100)]
    rows[-1] = ["late", True, None, ""]
    sheet.write_matrix("C3", rows)
    book.commit()

    def fail() -> Iterator[list[float]]:
        for i in range(1099):
            yield [i + 0.5] * 4
        raise RuntimeError("last row")

    with pytest.raises(RuntimeError, match="last row"):
        sheet.write_matrix("C3", fail())
    sheet.range("D258:E259").clear()
    sheet.write("E259", number=999_999_999_999_999)
    for read in (sheet, ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")):
        assert read.cell("D3").number == 0.125
        assert read.cell("D258").type == ruxcel.CellType.EMPTY
        assert read.cell("E259").number == 999_999_999_999_999
        assert read.cell("D553").number == 550.125
        assert read.cell("C1102").value == "late"
        assert read.cell("D1102").boolean is True
        assert read.cell("E1102").type == ruxcel.CellType.EMPTY
        assert read.cell("F1102").type == ruxcel.CellType.TEXT


def test_repeated_utf8_sequences_keep_cell_boundaries() -> None:
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    rows = [["界", "", "ab", "🙂"] for _ in range(600)]
    rows[255] = ["界", "a", "b", "🙂"]
    rows[-1][-1] = "last"
    sheet.write_matrix("A1", rows)
    book.commit()
    sheet.cell("C301").clear()
    sheet.write("A302", text="changed")
    for view in (sheet, ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")):
        assert view.cell("B256").value == "a"
        assert view.cell("C256").value == "b"
        assert view.cell("B300").type == ruxcel.CellType.TEXT
        assert view.cell("C301").type == ruxcel.CellType.EMPTY
        assert view.cell("A302").value == "changed"
        assert view.cell("C512").value == "ab"
        assert view.cell("D512").value == "🙂"
        assert view.cell("D600").value == "last"
