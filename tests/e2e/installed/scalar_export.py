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
            assert border is not None and border.left is not None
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
        assert dimension is not None and dimension.get("ref") == "B3:B1202"
    assert_package_relationships(path.read_bytes())
    read = ruxcel.Workbook.open_read(path).worksheet("Data")
    assert read.cell("B4").value == "ok"
    assert read.cell("B1202").value == "001199"
