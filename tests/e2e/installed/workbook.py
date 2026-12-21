import ctypes
import os
import subprocess
import sys
import warnings
import zlib
from array import array
from collections import UserDict, defaultdict
from collections.abc import Callable, Hashable, Iterator, Mapping
from configparser import ConfigParser
from datetime import UTC, date, datetime, time, timedelta, timezone
from decimal import Decimal
from importlib.metadata import version
from io import BytesIO
from math import ceil
from pathlib import Path
from posixpath import dirname, join, normpath
from struct import pack
from types import MappingProxyType
from typing import Any, Literal, NamedTuple, cast, override
from xml.etree import ElementTree
from xml.sax.saxutils import escape
from zipfile import ZIP_DEFLATED, ZipFile
from zoneinfo import ZoneInfo

import numpy
import pytest

import ruxcel


def assert_package_relationships(data: bytes) -> None:
    with ZipFile(BytesIO(data)) as archive:
        names = set(archive.namelist())
        content_types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
        overrides = {
            item.attrib["PartName"].lstrip("/")
            for item in content_types
            if item.tag.endswith("Override")
        }
        defaults = {
            item.attrib["Extension"].lower()
            for item in content_types
            if item.tag.endswith("Default")
        }
        assert all(
            name == "[Content_Types].xml"
            or name in overrides
            or name.rsplit(".", 1)[-1].lower() in defaults
            for name in names
        )
        namespace = "{http://schemas.openxmlformats.org/package/2006/relationships}"
        for relationship in (name for name in names if name.lower().endswith(".rels")):
            root = ElementTree.fromstring(archive.read(relationship))
            assert root.tag == f"{namespace}Relationships"
            base = "" if relationship == "_rels/.rels" else dirname(dirname(relationship))
            ids: set[str] = set()
            for item in root.findall(f"{namespace}Relationship"):
                identifier = item.attrib["Id"]
                assert identifier not in ids
                ids.add(identifier)
                if item.get("TargetMode") == "External":
                    continue
                target = item.attrib["Target"]
                target = (
                    target.lstrip("/")
                    if target.startswith("/")
                    else normpath(f"{base}/{target}")
                    if base
                    else target
                )
                assert target in names


def test_workbook_creates_named_worksheet() -> None:
    assert ruxcel.__version__ == version("ruxcel")
    assert type(ruxcel.Workbook.new()) is ruxcel.Workbook

    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    assert type(worksheet) is ruxcel.Worksheet
    assert worksheet.name == "Report"
    with pytest.raises(ValueError, match=r"invalid worksheet name"):
        workbook.add_worksheet("Report")


@pytest.mark.parametrize("name", ["Extra", "A\tB\nC\rD🚀"], ids=["plain", "xml-whitespace"])
def test_open_edit_add_worksheet_round_trip(name: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Source").write("A1", text="Keep")
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())

    # Act
    extra = edited.add_worksheet(name)
    extra.write("A1", text="New")
    visible = edited.worksheet(name).cell("A1").value
    saved = edited.to_bytes()
    edited.commit()
    repeated = edited.to_bytes()

    # Assert
    assert visible == "New"
    assert extra.cell("A1").value == "New"
    for data in (saved, repeated):
        assert_package_relationships(data)
        reopened = ruxcel.Workbook.open_read_bytes(data)
        assert reopened.worksheet("Source").cell("A1").value == "Keep"
        assert reopened.worksheet(name).cell("A1").value == "New"
        with ZipFile(BytesIO(data)) as archive:
            root = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            sheets = root.findall("{*}sheets/{*}sheet")
            assert [sheet.attrib["name"] for sheet in sheets] == ["Source", name]


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("original", "invalid"),
    [
        pytest.param("Data", "Data", id="exact"),
        pytest.param("Data", "dATA", id="ascii-duplicate"),
        pytest.param("Café", "CAFÉ", id="unicode-duplicate"),
        pytest.param("Data", "'Jan", id="leading-apostrophe"),
        pytest.param("Data", "Jan'", id="trailing-apostrophe"),
        pytest.param("Data", "A\x00B", id="null"),
        pytest.param("Data", "A\x01B", id="control"),
        pytest.param("Data", "A\x1fB", id="unit-separator"),
        pytest.param("Data", "A\ufffeB", id="fffe"),
        pytest.param("Data", "A\uffffB", id="ffff"),
    ],
)
def test_add_worksheet_rejects_invalid_name_before_mutation(
    opened: bool, original: str, invalid: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet(original).write("A1", text="Keep")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())

    # Act / Assert
    with pytest.raises(ValueError, match="add_worksheet"):
        workbook.add_worksheet(invalid)

    # Assert
    assert workbook.worksheet(original).cell("A1").value == "Keep"
    with ZipFile(BytesIO(workbook.to_bytes())) as archive:
        root = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        assert [sheet.attrib["name"] for sheet in root.findall("{*}sheets/{*}sheet")] == [original]


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_add_worksheet_allows_distinct_names_and_internal_apostrophe(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Straße").write("A1", number=1)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())

    # Act
    workbook.add_worksheet("Strasse").write("A1", number=2)
    workbook.add_worksheet("O'Brien")
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    assert_package_relationships(saved)
    assert restored.worksheet("Straße").cell("A1").number == 1
    assert restored.worksheet("Strasse").cell("A1").number == 2
    assert restored.worksheet("O'Brien").cell("A1").type is ruxcel.CellType.EMPTY


def test_worksheet_returns_blank_cell_view() -> None:
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")

    cell = worksheet.cell("A1")

    assert type(cell) is ruxcel.Cell
    assert cell.value == ""


def test_worksheet_writes_text() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", text="Hello")
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())

    # Assert
    assert worksheet.cell("A1").value == "Hello"
    assert reopened.worksheet("Report").cell("A1").value == "Hello"
    with pytest.raises(TypeError):
        worksheet.write("A1")  # type: ignore[call-overload]  # intentional invalid call
    with pytest.raises(TypeError):
        worksheet.write(  # type: ignore[call-overload]  # intentional invalid call
            "A1", text="Hello", number=1
        )


def test_worksheet_writes_number() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", number=12.5)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())

    # Assert
    assert worksheet.cell("A1").value == "12.5"
    assert reopened.worksheet("Report").cell("A1").value == "12.5"
    assert worksheet.cell("A1").type is ruxcel.CellType.NUMBER
    assert worksheet.cell("A1").number == 12.5
    with pytest.raises(TypeError):
        _ = worksheet.cell("A2").number
    with pytest.raises(ValueError, match=r"15 significant digits"):
        worksheet.write("A2", number=1234567890123456)
    with pytest.raises(ValueError, match=r"15 significant digits"):
        worksheet.write("A2", number=float("nan"))


def test_worksheet_writes_boolean() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", boolean=True)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())

    # Assert
    assert worksheet.cell("A1").type is ruxcel.CellType.BOOLEAN
    assert worksheet.cell("A1").boolean is True
    assert reopened.worksheet("Report").cell("A1").boolean is True


def test_worksheet_distinguishes_blank_from_empty_text() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", text="")
    worksheet.write("A2", blank=True)
    worksheet.write("A3", text=None)

    # Assert
    assert worksheet.cell("A1").type is ruxcel.CellType.TEXT
    assert worksheet.cell("A1").value == ""
    assert worksheet.cell("A2").type is ruxcel.CellType.EMPTY
    assert worksheet.cell("A3").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_worksheet_round_trips_spreadsheet_text(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if opened:
        sheet.write("A1", text="old")
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    samples = [
        ("a\rb", "a_x000D_b"),
        ("a\r\nb", "a_x000D_\nb"),
        ("a\nb\tc", "a\nb\tc"),
        ("_x000D_", "_x005F_x000D_"),
        ("_x0041_", "_x005F_x0041_"),
        ("_x005F_x0041_", "_x005F_x005F_x005F_x0041_"),
        ("_x0041\r_x0041\x01", "_x005F_x0041_x000D__x005F_x0041_x0001_"),
        ("A\x01B\x02", "A_x0001_B_x0002_"),
        ("\ufffe\uffff", "_xFFFE__xFFFF_"),
        ("_x0😀", "_x0😀"),
        (" _x00ÉÉ &amp; <_x000D", " _x00ÉÉ &amp; <_x000D"),
    ]
    values = [value for value, _ in samples]

    # Act
    for row, value in enumerate(values, 1):
        sheet.write(f"A{row}", text=value)
    sheet.write_matrix("B1", [[value] for value in values])
    saved = workbook.to_bytes()
    resaved = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for data in saved, resaved:
        assert_package_relationships(data)
        assert _xml_report_text(data) == {
            f"{column}{row}": encoded
            for row, (_, encoded) in enumerate(samples, 1)
            for column in "AB"
        }
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        with ruxcel.scan_batches(
            data, sheet="Report", config=ruxcel.BatchConfig(end_column="B")
        ) as batches:
            rows = [row for batch in batches for row in batch.rows]
        assert [[cell.value for cell in row] for row in rows] == [[v, v] for v in values]
        for column in "AB":
            cells = [restored.cell(f"{column}{i}") for i in range(1, len(values) + 1)]
            assert [cell.value for cell in cells] == values


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_worksheet_round_trips_empty_text_and_blanks(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_row("A1", ["old", "old", "old"])
    style = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    sheet.range("A1:C2").set_style(style)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    text = (ruxcel.CellType.TEXT, "")
    blank = (ruxcel.CellType.EMPTY, "")
    expected = [
        [text, blank, blank],
        [text, blank, (ruxcel.CellType.TEXT, "keep")],
        [text, blank, (ruxcel.CellType.NUMBER, "7")],
    ]

    def values(report: ruxcel.Worksheet) -> list[list[tuple[ruxcel.CellType, str]]]:
        rows = [[report.cell(f"{column}{row}") for column in "ABC"] for row in (1, 2, 3)]
        return [[(cell.type, cell.value) for cell in row] for row in rows]

    # Act
    sheet.write("A1", text="")
    sheet.write("B1", blank=True)
    sheet.write("C1", text=None)
    sheet.write("D1", formula=ruxcel.Formula('=""', ""))
    sheet.write_matrix("A2", [["", None, "keep"]])
    sheet.write_row("A3", ["", None, 7])
    pending = values(sheet)
    workbook.commit()
    saved = workbook.to_bytes()
    repeated = workbook.to_bytes()
    resaved = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    assert pending == values(sheet) == expected
    for data in saved, repeated, resaved:
        assert_package_relationships(data)
        assert _xml_report_text(data) == {"A1": "", "A2": "", "C2": "keep", "A3": ""}
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        assert values(restored) == expected
        plain_font = restored.cell("A3").style.font
        assert plain_font is not None
        assert plain_font.color is None
        assert restored.cell("D1").formula.cached_value == ""
        formats = _xml_values_formats_and_bold(data)
        for address in "A1", "B1", "C1", "A2", "B2":
            assert formats[address][1:] == ("0.000", True)
            direct = restored.cell(address).style
            assert direct.number_format == "0.000"
            assert direct.font is not None
            assert direct.font.bold
        with ruxcel.scan_batches(
            data, sheet="Report", config=ruxcel.BatchConfig(end_column="C")
        ) as batches:
            rows = [row for batch in batches for row in batch.rows]
        assert [[(cell.type, cell.value) for cell in row] for row in rows] == expected


def test_worksheet_writes_dates_and_datetimes() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    moment = datetime(2026, 9, 7, 12, 30, tzinfo=UTC)

    # Act
    worksheet.write("A1", date=date(2026, 9, 7))
    worksheet.write("A2", datetime=moment)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())

    # Assert
    assert worksheet.cell("A1").type is ruxcel.CellType.DATE
    assert worksheet.cell("A1").date == date(2026, 9, 7)
    assert worksheet.cell("A2").type is ruxcel.CellType.DATETIME
    assert worksheet.cell("A2").datetime == moment.replace(tzinfo=None)
    assert reopened.worksheet("Report").cell("A1").date == date(2026, 9, 7)
    assert reopened.worksheet("Report").cell("A2").datetime == moment.replace(tzinfo=None)


_FORMAT_REWRITES: list[Callable[[str], str] | None] = [
    None,
    lambda xml: xml.replace("<numFmt ", "<numFmt\n"),
    lambda xml: ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode"),
    lambda xml: xml.replace("yyyy-mm-dd", "&#121;&#121;&#121;&#121;-mm-&#100;&#100;").replace(
        "hh:mm:ss", "&#104;&#104;:mm:&#115;&#115;"
    ),
]


@pytest.mark.parametrize("date_1904", [False, True], ids=["1900", "1904"])
@pytest.mark.parametrize(
    "rewrite",
    _FORMAT_REWRITES,
    ids=["original", "newline", "prefixed", "character-references"],
)
def test_midnight_formats_round_trip(date_1904: bool, rewrite: Callable[[str], str] | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    day = date(1904, 1, 2)
    midnight = datetime.combine(day, time())
    sheet.write("A1", date=day)
    sheet.write("B1", datetime=midnight)
    source = workbook.to_bytes()
    if date_1904:
        source = _with_date_1904(source)
    if rewrite is not None:
        source = replace_zip_part(source, "xl/styles.xml", rewrite)
    serial = "1" if date_1904 else "1463"

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(source)
    saved = edited.to_bytes()
    opened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    with ruxcel.scan_batches(
        saved, sheet="Report", config=ruxcel.BatchConfig(end_column="B")
    ) as batches:
        streamed = next(batches).rows[0]

    # Assert
    assert_package_relationships(saved)
    cells = _xml_values_formats_and_bold(saved)
    assert cells["A1"][:2] == (serial, "yyyy-mm-dd")
    assert cells["B1"][:2] == (serial, "yyyy-mm-dd hh:mm:ss")
    for current in (sheet, edited.worksheet("Report"), opened):
        assert current.cell("A1").type is ruxcel.CellType.DATE
        assert current.cell("A1").date == day
        assert current.cell("B1").type is ruxcel.CellType.DATETIME
        assert current.cell("B1").datetime == midnight
    assert streamed[0].type is ruxcel.CellType.DATE
    assert streamed[0].date == day
    assert streamed[1].type is ruxcel.CellType.DATETIME
    assert streamed[1].datetime == midnight


def test_table_sort_preserves_time_hidden_by_date_format() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(number_format="yyyy-mm-dd")
    noon = datetime.combine(date(2025, 1, 1), time(12))
    morning = datetime.combine(date(2025, 1, 2), time(6))
    sheet.write("A1", text="When")
    sheet.write("B1", text="Rank")
    sheet.write("A2", datetime=noon, style=style)
    sheet.write("B2", number=2)
    sheet.write("A3", datetime=morning, style=style)
    sheet.write("B3", number=1)
    source = workbook.to_bytes()
    spec = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey("Rank")])

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(source)
    edited.worksheet("Report").add_table("A1:B3", spec)
    saved = edited.to_bytes()
    opened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    with ruxcel.scan_batches(
        saved, sheet="Report", config=ruxcel.BatchConfig(start_row=2, end_column="A")
    ) as batches:
        rows = next(batches).rows

    # Assert
    assert_package_relationships(saved)
    cells = _xml_values_formats_and_bold(saved)
    assert cells["A2"][:2] == ("45659.25", "yyyy-mm-dd")
    assert cells["A3"][:2] == ("45658.5", "yyyy-mm-dd")
    assert opened.cell("A2").datetime == rows[0][0].datetime == morning
    assert opened.cell("A3").datetime == rows[1][0].datetime == noon


@pytest.mark.parametrize(
    ("code", "zero_type"),
    [
        ("yyyy-mm-dd;yyyy-mm-dd;yyyy-mm-dd hh:mm:ss", ruxcel.CellType.DATETIME),
        ("yyyy-mm-dd;yyyy-mm-dd;[h]:mm", ruxcel.CellType.NUMBER),
        ('yyyy-mm-dd ";";[h]:mm', ruxcel.CellType.DATE),
    ],
)
def test_date_format_sections_in_1904(code: str, zero_type: ruxcel.CellType) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(number_format=code)
    sheet.write("A1", number=0, style=style)
    sheet.write("B1", number=1, style=style)
    source = _with_date_1904(workbook.to_bytes())

    # Act
    opened = ruxcel.Workbook.open_read_bytes(source).worksheet("Report")
    with ruxcel.scan_batches(
        source, sheet="Report", config=ruxcel.BatchConfig(end_column="B")
    ) as batches:
        streamed = next(batches).rows[0]

    # Assert
    assert opened.cell("B1").date == streamed[1].date == date(1904, 1, 2)
    for cell in (opened.cell("A1"), streamed[0]):
        assert cell.type is zero_type
        if zero_type is ruxcel.CellType.DATETIME:
            assert cell.datetime == datetime.combine(date(1904, 1, 1), time())
        elif zero_type is ruxcel.CellType.DATE:
            assert cell.date == date(1904, 1, 1)
        else:
            assert cell.number == 0


@pytest.mark.parametrize(
    ("serial", "code"),
    [
        (60, "yyyy-mm-dd hh:mm:ss"),
        (2958466, "yyyy-mm-dd hh:mm:ss"),
        (1, "hh:mm:ss"),
        (1.5, "[h]:mm"),
        (42, '0.00 "days"'),
        (42, r"0\d"),
        (42, "[Red]0"),
        (45658, "[>=46000]yyyy-mm-dd hh:mm:ss;[h]:mm"),
    ],
)
def test_number_formats_keep_raw_serial(serial: float, code: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=serial, style=ruxcel.Style(number_format=code))

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    saved = edited.to_bytes()
    opened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    with ruxcel.scan_batches(
        saved, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
    ) as batches:
        streamed = next(batches).rows[0][0]

    # Assert
    assert_package_relationships(saved)
    assert _xml_values_formats_and_bold(saved)["A1"][:2] == (str(serial), code)
    for cell in (edited.worksheet("Report").cell("A1"), opened.cell("A1"), streamed):
        assert cell.type is ruxcel.CellType.NUMBER
        assert cell.number == serial
    assert opened.cell("A1").style.number_format == code


@pytest.mark.parametrize(
    ("format_id", "expected"),
    [
        (14, ruxcel.CellType.DATE),
        (15, ruxcel.CellType.DATE),
        (16, ruxcel.CellType.DATE),
        (17, ruxcel.CellType.DATE),
        (22, ruxcel.CellType.DATETIME),
        (20, ruxcel.CellType.NUMBER),
        (46, ruxcel.CellType.NUMBER),
    ],
)
def test_builtin_serial_formats(format_id: int, expected: ruxcel.CellType) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=45658, style=ruxcel.Style(number_format="yyyy-mm-dd"))
    sheet.write("B1", number=45658, style=ruxcel.Style(number_format='yyyy-mm-dd "days"'))
    data = workbook.to_bytes()
    style_id = _xml_style_ids(data)["A1"]

    def use_builtin(xml: str) -> str:
        styles = ElementTree.fromstring(xml)
        styles.findall("{*}cellXfs/{*}xf")[style_id].set("numFmtId", str(format_id))
        return ElementTree.tostring(styles, encoding="unicode")

    source = replace_zip_part(data, "xl/styles.xml", use_builtin)

    # Act
    opened = ruxcel.Workbook.open_read_bytes(source).worksheet("Report")
    with ruxcel.scan_batches(
        source, sheet="Report", config=ruxcel.BatchConfig(end_column="B")
    ) as batches:
        streamed = next(batches).rows[0]

    # Assert
    assert opened.cell("A1").type is streamed[0].type is expected
    assert opened.cell("B1").date == streamed[1].date == date(2025, 1, 1)


def test_reader_rounds_datetime_microseconds_across_day_boundary() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    source_moment = datetime(1900, 1, 2, tzinfo=UTC)
    before_midnight = datetime(1900, 1, 1, 23, 59, 59, 999999, tzinfo=UTC).replace(tzinfo=None)
    next_midnight = source_moment.replace(tzinfo=None)
    for address in ("A1", "A2", "A3", "A4"):
        worksheet.write(address, datetime=source_moment)
    day_microseconds = 86_400_000_000.0

    # Act
    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: (
            xml.replace("<v>2</v>", f"<v>{2.0 - 1.4 / day_microseconds}</v>", 1)
            .replace("<v>2</v>", f"<v>{2.0 - 0.4 / day_microseconds}</v>", 1)
            .replace("<v>2</v>", f"<v>{2.0 + 0.4 / day_microseconds}</v>", 1)
            .replace("<v>2</v>", "<v>60</v>", 1)
        ),
    )
    reopened = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    with ruxcel.scan_batches(
        data, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
    ) as batches:
        rows = next(batches).rows

    # Assert
    assert reopened.cell("A1").datetime == rows[0][0].datetime == before_midnight
    assert reopened.cell("A2").datetime == rows[1][0].datetime == next_midnight
    assert reopened.cell("A3").datetime == rows[2][0].datetime == next_midnight
    assert reopened.cell("A4").number == rows[3][0].number == 60


def test_out_of_range_date_serial_is_number() -> None:
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write("A1", date=date(1900, 3, 1))
    worksheet.write("A2", datetime=datetime(1900, 3, 1, 12, tzinfo=UTC))
    fixture = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace("<v>61</v>", "<v>2958466</v>").replace(
            "<v>61.5</v>", "<v>2958466.5</v>"
        ),
    )

    opened = ruxcel.Workbook.open_read_bytes(fixture).worksheet("Report")
    assert opened.cell("A1").type is ruxcel.CellType.NUMBER
    assert opened.cell("A1").number == 2958466
    assert opened.cell("A2").type is ruxcel.CellType.NUMBER
    assert opened.cell("A2").number == 2958466.5

    with ruxcel.scan_batches(
        fixture, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
    ) as batches:
        cells = next(batches).rows

    assert cells[0][0].type is ruxcel.CellType.NUMBER
    assert cells[0][0].number == 2958466
    assert cells[1][0].type is ruxcel.CellType.NUMBER
    assert cells[1][0].number == 2958466.5


def test_opened_workbook_preserves_date_1904() -> None:
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A1", date=date(1904, 1, 2))
    fixture = _with_date_1904(source.to_bytes())

    assert ruxcel.Workbook.open_read_bytes(fixture).worksheet("Report").cell("A1").date == date(
        1904, 1, 2
    )
    no_op = ruxcel.Workbook.open_edit_bytes(fixture).to_bytes()
    with ZipFile(BytesIO(no_op)) as archive:
        assert b'date1904="1"' in archive.read("xl/workbook.xml")
    assert ruxcel.Workbook.open_read_bytes(no_op).worksheet("Report").cell("A1").date == date(
        1904, 1, 2
    )

    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    edited.worksheet("Report").write("A2", date=date(1904, 1, 3))
    saved = edited.to_bytes()

    with ZipFile(BytesIO(saved)) as archive:
        assert b'date1904="1"' in archive.read("xl/workbook.xml")
        assert b"<v>2</v>" in archive.read("xl/worksheets/sheet1.xml")
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert reopened.cell("A1").date == date(1904, 1, 2)
    assert reopened.cell("A2").date == date(1904, 1, 3)

    default_system = ruxcel.Workbook.new()
    default_system.add_worksheet("Report").write("A1", date=date(1900, 3, 1))
    default_saved = ruxcel.Workbook.open_edit_bytes(default_system.to_bytes()).to_bytes()
    with ZipFile(BytesIO(default_saved)) as archive:
        assert b'date1904="1"' not in archive.read("xl/workbook.xml")
    assert ruxcel.Workbook.open_read_bytes(default_saved).worksheet("Report").cell(
        "A1"
    ).date == date(1900, 3, 1)


@pytest.mark.parametrize("flag", ["1", " 1 ", " true "], ids=["one", "padded-one", "padded-true"])
def test_prefixed_workbook_preserves_date_1904(flag: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A1", date=date(1904, 1, 2))
    data = replace_zip_part(
        _with_date_1904(source.to_bytes()),
        "xl/workbook.xml",
        lambda xml: ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode").replace(
            'date1904="1"', f'date1904="{flag}"'
        ),
    )
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = next(batches).rows[0][0].date
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Report").write("A2", date=date(1904, 1, 3))
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert opened.cell("A1").date == streamed == restored.cell("A1").date == date(1904, 1, 2)
    assert restored.cell("A2").date == date(1904, 1, 3)
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert workbook.find(f"{{*}}workbookPr[@date1904='{flag}']") is not None
    assert sheet.findtext(".//{*}c[@r='A2']/{*}v") == "2"


def test_workbook_defaults_format_semantic_values() -> None:
    # Arrange
    defaults = ruxcel.WorkbookDefaults(
        number="0.0",
        money="€0.00",
        percent="0%",
        date="dd/mm/yyyy",
        datetime="dd/mm/yyyy hh:mm",
        time="hh:mm",
    )
    workbook = ruxcel.Workbook.new(defaults=defaults)
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", number=1)
    worksheet.write("A2", money=2)
    worksheet.write("A3", percent=0.5)
    worksheet.write("A4", date=date(2026, 9, 7))
    worksheet.write("A5", datetime=datetime(2026, 9, 7, 12, 30, tzinfo=UTC))
    worksheet.write("A6", time=time(12, 30))
    worksheet.write("A7", money=2, style=ruxcel.Style(number_format="0.000"))
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())
    default_workbook = ruxcel.Workbook.new()
    default_worksheet = default_workbook.add_worksheet("Default")
    default_worksheet.write("A1", money=2)

    # Assert
    assert worksheet.cell("A1").style.number_format == "0.0"
    assert worksheet.cell("A2").style.number_format == "€0.00"
    assert worksheet.cell("A3").style.number_format == "0%"
    assert worksheet.cell("A4").style.number_format == "dd/mm/yyyy"
    assert worksheet.cell("A5").style.number_format == "dd/mm/yyyy hh:mm"
    assert worksheet.cell("A6").style.number_format == "hh:mm"
    assert worksheet.cell("A7").style.number_format == "0.000"
    assert restored.worksheet("Report").cell("A1").number == 1
    assert [
        restored.worksheet("Report").cell(address).style.number_format
        for address in ("A1", "A2", "A3", "A4", "A5", "A6", "A7")
    ] == ["0.0", "€0.00", "0%", "dd/mm/yyyy", "dd/mm/yyyy hh:mm", "hh:mm", "0.000"]
    assert default_worksheet.cell("A1").style.number_format == "$#,##0.00"


@pytest.mark.parametrize("mode", ["new", "edit-1900", "edit-1904"])
def test_batch_dates_use_workbook_formats(mode: str) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    defaults = ruxcel.WorkbookDefaults(date="dd-mm-yyyy", datetime="dd-mm-yyyy hh:mm:ss")
    workbook = ruxcel.Workbook.new(defaults=defaults)
    sheet = workbook.add_worksheet("Report")
    if mode != "new":
        source = workbook.to_bytes()
        if mode == "edit-1904":
            source = _with_date_1904(source)
        workbook = ruxcel.Workbook.open_edit_bytes(source)
        sheet = workbook.worksheet("Report")
    day = date(1904, 1, 2)
    midnight = datetime.combine(day, time())
    frame = pyarrow.table({"day": [day], "when": [midnight]})
    date_format = "dd-mm-yyyy" if mode == "new" else "yyyy-mm-dd"
    time_format = f"{date_format} hh:mm:ss"
    serial = "1" if mode == "edit-1904" else "1463"
    dates = ("A1", "A2", "A3", "A4", "B4", "C4", "A6", "B6", "A8")
    datetimes = ("B1", "B2", "B3", "A5", "B5", "C5", "C6", "D6", "B8")

    # Act
    sheet.write("A1", date=day)
    sheet.write("B1", datetime=midnight)
    sheet.write_matrix("A2", [[day, midnight]])
    sheet.write_row("A3", [day, midnight])
    sheet.write_column("A4", [day, midnight])
    sheet.fill_range("B4:C4", day)
    sheet.fill_range("B5:C5", midnight)
    sheet.range("A6:B6").fill(day)
    sheet.range("C6:D6").fill(midnight)
    sheet.write_dataframe("A7", frame)
    rendered = ruxcel.Template.compile(workbook).render({})
    visible = {a: sheet.cell(a).style.number_format for a in reversed(dates + datetimes)}
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert visible == dict.fromkeys(dates, date_format) | dict.fromkeys(datetimes, time_format)
    for data in saved, rendered.to_bytes():
        assert_package_relationships(data)
        xml = _xml_values_formats_and_bold(data)
        for address, code in visible.items():
            assert xml[address][:2] == (serial, code)
        for current in (
            sheet,
            rendered.worksheet("Report"),
            ruxcel.Workbook.open_read_bytes(data).worksheet("Report"),
            ruxcel.Workbook.open_edit_bytes(data).worksheet("Report"),
        ):
            for address in dates:
                cell = current.cell(address)
                assert cell.type is ruxcel.CellType.DATE
                assert cell.date == day
                assert cell.style.number_format == date_format
            for address in datetimes:
                cell = current.cell(address)
                assert cell.type is ruxcel.CellType.DATETIME
                assert cell.datetime == midnight
                assert cell.style.number_format == time_format


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("first", ["A1", "C1", None], ids=["forward", "reverse", "deferred"])
def test_batch_dates_respect_style_order(opened: bool, first: str | None) -> None:
    # Arrange
    named = {"day": ruxcel.Style(number_format="dd/mm/yyyy")}
    workbook = ruxcel.Workbook.new(named_styles=named)
    sheet = workbook.add_worksheet("Report")
    previous = ruxcel.Style(font=ruxcel.Font(bold=True), number_format="0.000")
    sheet.write("A1", text="old", style=previous)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes(), named_styles=named)
        sheet = workbook.worksheet("Report")
    day = date(2026, 1, 1)
    moment = datetime.combine(day, time(12))
    expected = {
        "A1": ("46023", "yyyy-mm-dd", True),
        "B1": ("46023.5", "yyyy-mm-dd hh:mm:ss", True),
        "C1": ("46023", "dd/mm/yyyy", True),
        "D1": ("46023", "dd/mm/yyyy", False),
        "E1": ("46023", "0.000", True),
    }

    # Act
    sheet.range("B1:C1").set_style(previous)
    sheet.write_row("A1", [day, moment, day])
    if first is not None:
        sheet.cell(first)
    sheet.range("C1:C1").patch_style(named["day"])
    sheet.fill_range("D1:D1", day)
    sheet.set_named_style("D1", "day")
    sheet.range("E1:E1").fill(day)
    sheet.range("E1:E1").set_style(previous)
    snapshot = ruxcel.Template.compile(workbook).render({})
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert _xml_values_formats_and_bold(snapshot.to_bytes()) == expected
    assert _xml_values_formats_and_bold(saved) == expected
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    for current in sheet, snapshot.worksheet("Report"), reopened:
        assert current.cell("B1").datetime == moment
        for address in ("A1", "C1", "D1"):
            assert current.cell(address).date == day
    assert reopened.cell("E1").number == 46023


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_batch_dates_keep_explicit_table_formats(opened: bool) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    day = date(2026, 1, 1)
    moment = datetime.combine(day, time(12))
    formats = {"Day": "dd/mm/yyyy", "Serial": "0.000"}
    spec = ruxcel.TableSpec(name="Dates", header_first_row=True, column_formats=formats)
    frame = pyarrow.table({"Day": [day], "When": [moment], "Serial": [moment]})

    # Act
    sheet.write_dataframe("A1", frame, table=spec)
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    xml = _xml_values_formats_and_bold(data)
    assert xml["A2"][:2] == ("46023", "dd/mm/yyyy")
    assert xml["B2"][:2] == ("46023.5", "yyyy-mm-dd hh:mm:ss")
    assert xml["C2"][:2] == ("46023.5", "0.000")
    for current in sheet, restored:
        assert current.table("Dates").spec.column_formats == formats
        assert current.cell("A2").date == day
        assert current.cell("B2").datetime == moment
    assert restored.cell("C2").number == 46023.5


def test_batch_number_default_only_formats_unstyled_numbers() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(number="0.0"))
    sheet = workbook.add_worksheet("Report")
    sheet.range("B1:B2").set_style(ruxcel.Style(number_format="0.000"))
    sheet.range("C1:C2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))

    # Act
    sheet.write_row("A1", [1, 2, 3, True, "4", None])
    sheet.fill_range("A2:C2", 5)
    sheet.write("A3", number=6)
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert _number_and_format(current.cell("A3")) == (6, "0.0")
        for row in (1, 2):
            assert current.cell(f"A{row}").style.number_format == "0.0"
            assert current.cell(f"B{row}").style.number_format == "0.000"
            assert current.cell(f"C{row}").style.number_format == "General"
        assert current.cell("D1").boolean is True
        assert current.cell("E1").type is ruxcel.CellType.TEXT
        assert current.cell("F1").type is ruxcel.CellType.EMPTY
        for address in ("D1", "E1", "F1"):
            assert current.cell(address).style.number_format == "General"
    xml = _xml_values_formats_and_bold(data)
    assert xml["A1"] == ("1", "0.0", False)
    assert xml["B2"] == ("5", "0.000", False)
    assert xml["C2"] == ("5", None, True)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_write_uses_semantic_format_only_when_style_format_is_unset(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    previous = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    sheet.write("A1", number=1, style=previous)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    italic = ruxcel.Style(font=ruxcel.Font(italic=True))

    # Act
    sheet.write("A1", money=7, style=italic)
    sheet.write("A2", percent=0.25, style=italic)
    sheet.write("A3", date=date(2026, 9, 7), style=italic)
    sheet.write("A4", datetime=datetime(2026, 9, 7, 12, 30, tzinfo=UTC), style=italic)
    sheet.write("A5", time=time(12, 30), style=italic)
    sheet.write("A6", money=3, style=ruxcel.Style(number_format=ruxcel.UNSET))
    sheet.write("A7", money=3, style=ruxcel.Style(number_format=None))
    sheet.write("A8", money=3, style=ruxcel.Style.default())
    sheet.write("A9", money=3, style=ruxcel.Style(number_format="0.0000"))
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    cells = _xml_values_formats_and_bold(data)
    expected = ("$#,##0.00", "0.00%", "yyyy-mm-dd", "yyyy-mm-dd hh:mm:ss", "hh:mm:ss")
    for current in sheet, restored:
        for row, code in enumerate(expected, start=1):
            style = current.cell(f"A{row}").style
            assert style.number_format == code
            assert style.font is not None
            assert style.font.italic is True
            assert style.font.bold is False
            assert cells[f"A{row}"][1:] == (code, False)
        assert current.cell("A6").style.number_format == "$#,##0.00"
        assert current.cell("A7").style.number_format == "General"
        assert current.cell("A8").style.number_format == "General"
        assert current.cell("A9").style.number_format == "0.0000"


def test_repeated_number_write_respects_style_and_custom_default() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(number="0.0"))
    sheet = workbook.add_worksheet("Report")
    italic = ruxcel.Style(font=ruxcel.Font(italic=True))
    custom = ruxcel.Style(number_format="0.000")
    sheet.write("B1", number=1, style=custom)

    # Act
    outputs: list[bytes] = []
    for _ in range(2):
        sheet.write("A1", number=8, style=italic)
        sheet.write("B1", number=8)
        sheet.write("C1", number=8, style=ruxcel.Style(number_format=None))
        sheet.write("D1", number=8, style=ruxcel.Style.default())
        sheet.write("E1", number=8, style=custom)
        outputs.append(workbook.to_bytes())

    # Assert
    for data in outputs:
        assert _xml_values_formats_and_bold(data)["A1"] == ("8", "0.0", False)
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        for current in sheet, restored:
            assert _number_and_format(current.cell("A1")) == (8, "0.0")
            font = current.cell("A1").style.font
            assert font is not None
            assert font.italic is True
            assert current.cell("B1").style.number_format == "0.000"
            assert current.cell("C1").style.number_format == "General"
            assert current.cell("D1").style.number_format == "General"
            assert current.cell("E1").style.number_format == "0.000"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("sentinel", [None, "NA", "NaT"])
def test_nullable_alias_preserves_style_when_writing_blank(
    opened: bool, sentinel: str | None
) -> None:
    # Arrange
    missing = None if sentinel is None else getattr(pytest.importorskip("pandas"), sentinel)
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(number="0.0"))
    sheet = workbook.add_worksheet("Report")
    previous = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    addresses = [f"A{row}" for row in range(1, 12)] + ["B2"]
    for address in addresses:
        sheet.write(address, number=7, style=previous)
    sheet.write("A9", formula=ruxcel.Formula("=3+4", 7))
    sheet.write("A10", link="https://old.example.com")
    sheet.write("B1", link="https://keep.example.com")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    sheet.write("A1", date=missing)
    sheet.write("A2", datetime=missing)
    sheet.write("A3", time=missing)
    sheet.write("A4", number=missing)
    sheet.write("A5", money=missing)
    sheet.write("A6", percent=missing)
    sheet.write("A7", text=missing)
    sheet.write("A8", boolean=missing)
    sheet.write("A9", formula=missing)
    sheet.write("A10", link=missing)
    sheet.write("A11", error=missing)
    sheet.write("A12", number=missing)
    sheet.write_row("B2", [missing])
    sheet.write("B3", money=missing, style=ruxcel.Style(number_format="0.0000"))
    pending = [sheet.cell(address) for address in addresses]
    workbook.commit()
    committed = [sheet.cell(address) for address in addresses]
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    cells = _xml_values_formats_and_bold(data)
    for stage in pending, committed, [restored.cell(address) for address in addresses]:
        for cell in stage:
            assert cell.type is ruxcel.CellType.EMPTY
            assert cell.value == ""
            assert cell.style.number_format == "0.000"
            assert cell.style.font is not None
            assert cell.style.font.bold is True
    for address in addresses:
        assert cells[address] == (None, "0.000", True)
    for current in sheet, restored:
        assert current.cell("A12").type is ruxcel.CellType.EMPTY
        assert current.cell("A12").style.number_format == "General"
        assert current.cell("B1").link.url == "https://keep.example.com"
        assert current.cell("B3").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").style.number_format == "0.0000"
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    assert xml.find(".//{*}f") is None
    assert [link.get("ref") for link in xml.findall(".//{*}hyperlink")] == ["B1"]
    assert [item.get("Target") for item in relationships] == ["https://keep.example.com"]


@pytest.mark.parametrize("text", ["<NA>", "NA", "NaT"])
def test_missing_value_spellings_remain_text(text: str) -> None:
    # Arrange
    class NAType:
        @override
        def __str__(self) -> str:
            return text

    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")

    # Act
    sheet.write("A1", text=text)
    sheet.write_row("A2", [text])
    with pytest.raises(TypeError):
        sheet.write("A1", number=NAType())  # type: ignore[call-overload]  # unsupported value
    with pytest.raises(TypeError):
        sheet.write_row("A2", [NAType()])  # type: ignore[list-item]  # unsupported value
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, restored:
        for address in ("A1", "A2"):
            assert current.cell(address).type is ruxcel.CellType.TEXT
            assert current.cell(address).value == text


def test_missing_values_require_one_known_alias_or_literal_blank_true() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", link="https://keep.example.com", style=ruxcel.Style(number_format="0.000"))

    # Act
    with pytest.raises(TypeError):
        sheet.write("A1", unknown=None)  # type: ignore[call-overload]  # invalid alias
    with pytest.raises(TypeError):
        sheet.write("A1", number=None, text=None)  # type: ignore[call-overload]  # two aliases
    with pytest.raises(TypeError):
        sheet.write("A1", blank=None)  # type: ignore[call-overload]  # invalid blank
    with pytest.raises(TypeError):
        sheet.write("A1", blank=False)  # type: ignore[call-overload]  # invalid blank
    with pytest.raises(TypeError):
        sheet.write("A1", blank=numpy.bool_(True))  # type: ignore[call-overload]  # nonliteral

    # Assert
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")
    for current in sheet, restored:
        assert current.cell("A1").link.url == "https://keep.example.com"
        assert current.cell("A1").style.number_format == "0.000"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    "value",
    [
        float("nan"),
        float("inf"),
        float("-inf"),
        pytest.param(Decimal("sNaN"), id="signaling-nan"),
        pytest.param(Decimal("-NaN1"), id="nan-with-payload"),
        pytest.param(Decimal("Infinity"), id="decimal-infinity"),
        pytest.param(Decimal("1.0000000000000001"), id="decimal-precision"),
        pytest.param(Decimal("1e-500"), id="decimal-underflow"),
        pytest.param(Decimal("-1e-100000000"), id="decimal-large-exponent"),
        pytest.param(Decimal("1.23456789012345e-321"), id="decimal-subnormal-loss"),
        pytest.param(1.234567890123456, id="float-precision"),
        pytest.param(10**16 + 1, id="integer-precision"),
        pytest.param(10**4301 + 1, id="integer-string-limit"),
    ],
)
def test_nonfinite_numbers_or_excess_precision_leave_cells_unchanged(
    opened: bool, value: float | Decimal
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("C8", number=7, style=ruxcel.Style(number_format="0.000"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    with pytest.raises(ValueError, match=r"write: Report!C8: .*finite"):
        sheet.write("C8", number=value)
    with pytest.raises(ValueError, match=r"write: Report!C8: .*finite"):
        sheet.write("C8", money=value)
    with pytest.raises(ValueError, match=r"write: Report!C8: .*finite"):
        sheet.write("C8", percent=value)
    with pytest.raises(ValueError, match=r"write_row: Report!C8: .*finite"):
        sheet.write_row("C8", [None, value])
    with pytest.raises(ValueError, match=r"write_column: Report!C8: .*finite"):
        sheet.write_column("C8", [None, value])
    with pytest.raises(ValueError, match=r"write_matrix: Report!C8: .*finite"):
        sheet.write_matrix("C8", [[None], [value]])
    if isinstance(value, float):
        with pytest.raises(ValueError, match=r"write_matrix: Report!C8: .*finite"):
            sheet.write_matrix("C8", numpy.array([[1.0, value]]))
    with pytest.raises(ValueError, match=r"fill_range: Report!C8:D9: .*finite"):
        sheet.fill_range("C8:D9", value)
    with pytest.raises(ValueError, match=r"Range\.fill: Report!C8:D9: .*finite"):
        sheet.range("C8:D9").fill(value)
    pending = _number_and_format(sheet.cell("C8"))
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == (7, "0.000")
    assert_package_relationships(data)
    assert _xml_values_formats_and_bold(data) == {"C8": ("7", "0.000", False)}
    for current in sheet, restored:
        assert _number_and_format(current.cell("C8")) == (7, "0.000")
        for address in ("D8", "C9", "D9"):
            assert current.cell(address).type is ruxcel.CellType.EMPTY


def test_matrix_builtin_integer_boundary_preserves_atomicity_and_types() -> None:
    # Arrange
    book = ruxcel.Workbook.new()
    sheet = book.add_worksheet("Data")
    last = 10**15 - 1
    sheet.write_matrix("A1", [[-last, last, 10**15, True, "#N/A", "", None]])

    # Act
    with pytest.raises(ValueError, match=r"write_matrix: Data!A1: .*15 significant digits"):
        sheet.write_matrix("A1", [["changed", -(10**15 + 1)]])
    restored = ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")

    # Assert
    for current in sheet, restored:
        assert current.cell("A1").number == -last
        assert current.cell("B1").number == last
        assert current.cell("C1").number == 10**15
        assert current.cell("D1").boolean is True
        assert current.cell("E1").value == "#N/A"
        assert current.cell("F1").type is ruxcel.CellType.TEXT
        assert current.cell("F1").value == ""
        assert current.cell("G1").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_numeric_scalars_preserve_representable_small_decimals_and_zero(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=7)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    values = {
        "A1": Decimal("1.23456789012345e-307"),
        "B1": Decimal("1.00e-321"),
        "C1": Decimal("-5e-324"),
        "D1": Decimal("0e100000000"),
        "E1": Decimal("-0e-100000000"),
    }

    # Act
    sheet.write("A1", number=values["A1"])
    sheet.write_row("B1", [values[address] for address in ("B1", "C1", "D1", "E1")])
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    cells = _xml_values_formats_and_bold(data)
    for address, expected in values.items():
        number = cells[address][0]
        assert number is not None
        assert Decimal(number) == expected
        for current in sheet, restored:
            assert current.cell(address).number == float(expected)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_numeric_alias_rejects_text_and_bool_without_overwriting_batch(opened: bool) -> None:
    # Arrange
    class NumericText:
        @override
        def __str__(self) -> str:
            return "123"

    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_row("C3", ["123", True])
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    with pytest.raises(TypeError, match="write: Report!C3"):
        sheet.write("C3", money="123")  # type: ignore[call-overload]  # text
    with pytest.raises(TypeError, match="write: Report!C3"):
        sheet.write("C3", number=NumericText())  # type: ignore[call-overload]  # fake number
    with pytest.raises(TypeError, match="write: Report!D3"):
        sheet.write("D3", percent=True)
    with pytest.raises(TypeError, match="write_row: Report!C3"):
        sheet.write_row("C3", [0, NumericText()])  # type: ignore[list-item]  # fake number
    workbook.commit()
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.cell("C3").type is ruxcel.CellType.TEXT
        assert current.cell("C3").value == "123"
        assert current.cell("D3").boolean is True


@pytest.mark.parametrize("numeric_type", [Decimal, numpy.float32])
def test_numeric_alias_rejects_text_with_spoofed_class(
    numeric_type: type[Decimal] | type[numpy.float32],
) -> None:
    # Arrange
    class FakeNumber(str):
        __class__ = numeric_type  # type: ignore[assignment]  # spoofed type

        class dtype:
            kind = "f"
            type = str

    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("C3", number=7)

    # Act
    with pytest.raises(TypeError, match="write: Report!C3"):
        sheet.write("C3", money=FakeNumber("123"))  # type: ignore[call-overload]  # text
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert _number_and_format(current.cell("C3")) == (7, "General")


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_numeric_scalars_keep_values_and_formats_despite_custom_text(opened: bool) -> None:
    # Arrange
    class LabelledInt(int):
        @override
        def __str__(self) -> str:
            return "123"

    class LabelledFloat(float):
        @override
        def __str__(self) -> str:
            return "123"

    class LabelledDecimal(Decimal):
        @override
        def __str__(self) -> str:
            return "123"

    class LabelledScalar(numpy.float32):
        class dtype:  # pyright: ignore[reportIncompatibleMethodOverride]  # spoofed dtype
            kind = "f"
            type = LabelledFloat

    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=0)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    expected = {
        "A1": 123456789012345,
        "A2": 19.95,
        "A3": 0.125,
        "B1": 17,
        "C1": 0.1,
        "D1": 1.25,
        "E1": 7,
        "B2": 1234567890123.45,
        "C2": 7.5,
        "D2": -0.75,
        "C3": 9.5,
        "D3": 9.5,
    }

    # Act
    sheet.write("A1", number=LabelledInt(123456789012345))
    sheet.write("A2", money=LabelledDecimal("19.9500"))
    sheet.write("A3", percent=LabelledFloat(0.125))
    # Optional NumPy scalar classes are outside the stub's built-in numeric types.
    scalars = [numpy.int64(17), numpy.float32(0.1), numpy.float64(1.25), LabelledScalar(7)]
    sheet.write_row("B1", scalars)  # type: ignore[arg-type]  # optional NumPy scalars
    sheet.write_column("B2", [Decimal("1234567890123.4500")])
    sheet.write_matrix("C2", [[Decimal("7.5")]])
    sheet.fill_range("C3:D3", Decimal("9.50"))
    sheet.range("D2:D2").fill(Decimal("-0.75"))
    pending = {address: sheet.cell(address).number for address in expected}
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == expected
    for current in sheet, restored:
        assert {address: current.cell(address).number for address in expected} == expected
        assert current.cell("A2").style.number_format == "$#,##0.00"
        assert current.cell("A3").style.number_format == "0.00%"
    assert_package_relationships(data)
    cells = _xml_values_formats_and_bold(data)
    assert {address: value for address, (value, _, _) in cells.items()} == {
        address: str(number) for address, number in expected.items()
    }
    assert cells["A2"][1] == "$#,##0.00"
    assert cells["A3"][1] == "0.00%"


@pytest.mark.parametrize(
    ("expression", "restored"),
    [
        ("=SUM(1, 2)", "=SUM(1, 2)"),
        ("{=SUM(1, 2)}", "=SUM(1, 2)"),
        ("{1,2}", "={1,2}"),
    ],
)
def test_worksheet_writes_formula(expression: str, restored: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", formula=expression)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())

    # Assert
    assert worksheet.cell("A1").type is ruxcel.CellType.FORMULA
    assert worksheet.cell("A1").formula.expression == expression
    assert reopened.worksheet("Report").cell("A1").formula.expression == restored


_formula_cache_cases = pytest.mark.parametrize(
    ("cache", "kind", "value"),
    [
        (None, "n", None),
        ("", "str", ""),
        ("001", "str", "001"),
        (" <report> & 2\r3 ", "str", " <report> & 2\r3 "),
        (2.5, "n", "2.5"),
        (False, "b", "0"),
        (True, "b", "1"),
        (ruxcel.ExcelError.NA, "e", "#N/A"),
    ],
    ids=["absent", "empty", "numeric-text", "text", "number", "false", "true", "error"],
)


def assert_formula_xml(
    xml: ElementTree.Element, address: str, expression: str, kind: str, value: str | None
) -> None:
    cell = xml.find(f".//{{*}}c[@r='{address}']")
    assert cell is not None
    assert cell.findtext("{*}f") == expression
    assert cell.get("t", "n") == kind
    assert cell.findtext("{*}v") == value


_formula_at_limit = '"É😀"&' + "1+" * 4093 + "1"


def _assert_report_formula(data: bytes, address: str, expression: str, cache: str | None) -> None:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert_formula_xml(xml, address, expression, "n", cache)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("cached", [False, True], ids=["string", "cached"])
def test_write_formula_length_before_replacing_cell(opened: bool, cached: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    valid = "=" + _formula_at_limit
    invalid = valid + "1"
    sheet.write("B2", formula=ruxcel.Formula(valid, 42) if cached else valid)
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"write: Report!B2.*formula.*8192"):
        sheet.write(
            "B2",
            formula=ruxcel.Formula(invalid, 7) if cached else invalid,
            style=ruxcel.Style(number_format="0.00"),
        )

    # Assert
    data, snapshots = _report_round_trip(workbook, "B2")
    for snapshot in snapshots:
        cell = snapshot["B2"]
        assert cell.expression == valid
        assert cell.cache == (42 if cached else None)
        assert cell.number_format == "General"
    _assert_report_formula(data, "B2", _formula_at_limit, "42" if cached else None)


@pytest.mark.parametrize(
    ("body", "prefix"),
    [
        ("IFS(TRUE,1)" + "+1" * 4087 + "0", "_xlfn."),
        ("LET(x,2,x)" + "+1" * 4088, "_xlfn."),
        ("LET(x,2,x)" + "+1" * 4085 + "+{1,2}", "_xlfn."),
        ("FILTER(A1,A1)" + "+1" * 4083 + "0", "_xlfn._xlws."),
    ],
    ids=["ifs", "let", "let-array-literal", "filter"],
)
def test_stored_formula_length_includes_writer_prefixes(body: str, prefix: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("B2", formula=ruxcel.Formula("=" + body, 42))
    overflow = "=+" + body

    # Act / Assert
    with pytest.raises(ValueError, match=r"write: Report!B2.*formula.*8192"):
        sheet.write("B2", formula=overflow)
    saved = workbook.to_bytes()
    opened = ruxcel.Workbook.open_edit_bytes(saved)
    stored = opened.worksheet("Report").cell("B2").formula
    sheet.write("C2", formula=stored)
    opened.worksheet("Report").write("C2", formula=overflow)

    # Assert
    assert sheet.cell("B2").value == "=" + body
    assert stored.expression == "=" + prefix + body
    assert stored.cached_value == 42
    _assert_report_formula(saved, "B2", prefix + body, "42")
    _assert_report_formula(workbook.to_bytes(), "C2", prefix + body, "42")
    _assert_report_formula(opened.to_bytes(), "C2", "+" + body, None)


@pytest.mark.parametrize(
    ("body", "prefix"),
    [
        ("LET(x,2,x)" + "+1" * 4085, "_xlfn."),
        ("FILTER(A1,A1)" + "+1" * 4080 + "0", "_xlfn._xlws."),
    ],
    ids=["let", "filter"],
)
def test_formula_length_includes_leading_array_literal(body: str, prefix: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    expression = "{1,2}+" + body
    sheet.write("B2", formula=ruxcel.Formula(expression, 42))

    # Act / Assert
    with pytest.raises(ValueError, match=r"write: Report!B2.*formula.*8192"):
        sheet.write("B2", formula=expression + "0")

    # Assert
    assert sheet.cell("B2").formula.expression == expression
    _assert_report_formula(workbook.to_bytes(), "B2", "{1,2}+" + prefix + body, "42")


_FORMULA_WRITES: list[tuple[Callable[[ruxcel.Worksheet, ruxcel.Formula], None], str, str]] = [
    (lambda s, f: s.write_row("A1", [1, f]), "write_row", "B1"),
    (lambda s, f: s.write_column("A1", [1, f]), "write_column", "A2"),
    (lambda s, f: s.write_matrix("A1", [[1, 2], [3, f]]), "write_matrix", "B2"),
    (lambda s, f: s.fill_range("A1:B2", f), "fill_range", "B2"),
    (lambda s, f: s.range("A1:B2").fill(f), "Range.fill", "B2"),
]


@pytest.mark.parametrize(
    ("opened", "overflow"),
    [
        (False, _formula_at_limit + "1"),
        (True, _formula_at_limit + "1"),
        (False, "=IFS(TRUE,1)" + "+1" * 4088),
    ],
    ids=["new", "opened", "writer-prefix"],
)
@pytest.mark.parametrize(
    ("write", "operation", "last"),
    _FORMULA_WRITES,
)
def test_batch_formula_length_before_first_cell(
    opened: bool,
    overflow: str,
    write: Callable[[ruxcel.Worksheet, ruxcel.Formula], None],
    operation: str,
    last: str,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    valid = "=" + _formula_at_limit
    write(sheet, ruxcel.Formula(valid, 42))
    sheet.write("A1", text="Keep")

    # Act / Assert
    with pytest.raises(ValueError, match=f"{operation}: Report!A1.*formula.*8192"):
        write(sheet, ruxcel.Formula(overflow, 7))

    # Assert
    data, snapshots = _report_round_trip(workbook, "A1", last)
    for snapshot in snapshots:
        assert snapshot["A1"].value == "Keep"
        assert snapshot[last].expression == valid
        assert snapshot[last].cache == 42
    _assert_report_formula(data, last, _formula_at_limit, "42")


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("typed", [True, False], ids=["typed", "formula"])
def test_template_formula_length_after_replacement(opened: bool, typed: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", text="{{ root.label }}")
    if typed:
        sheet.write("B2", text="{{ root.n }}")
        replacement = "=" + _formula_at_limit
        expected = _formula_at_limit
    else:
        sheet.write("B2", formula="=SUM({{ root.n }})")
        replacement = "1+" * 4093 + "1"
        expected = f"SUM({replacement})"
    template = _report_template(workbook, opened, render_formulas=True)

    # Act / Assert
    with pytest.raises(ValueError, match=r"Template.render: Report!B2.*formula.*8192"):
        template.render({"n": ruxcel.Formula(replacement + "1", 7), "label": "Discard"})
    rendered = template.render({"n": ruxcel.Formula(replacement, 42), "label": "Keep"})

    # Assert
    assert sheet.cell("A1").value == "{{ root.label }}"
    data, snapshots = _report_round_trip(rendered, "A1", "B2")
    for snapshot in snapshots:
        assert snapshot["A1"].value == "Keep"
        assert snapshot["B2"].expression == "=" + expected
        assert snapshot["B2"].cache == (42 if typed else None)
    _assert_report_formula(data, "B2", expected, "42" if typed else None)


def test_template_formula_length_includes_writer_prefix_after_substitution() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("B2", formula="=SUM({{ root.n }})")
    template = ruxcel.Template.compile(workbook, render_formulas=True)
    opened = ruxcel.Workbook.open_template_bytes(workbook.to_bytes(), render_formulas=True)
    body = "IFS(TRUE,1)" + "+1" * 4085
    overflow = {"n": ruxcel.Formula(body + "1")}

    # Act / Assert
    with pytest.raises(ValueError, match=r"Template.render: Report!B2.*formula.*8192"):
        template.render(overflow)
    saved = template.render({"n": ruxcel.Formula(body)}).to_bytes()
    edited = opened.render(overflow).to_bytes()

    # Assert
    _assert_report_formula(saved, "B2", f"SUM(_xlfn.{body})", None)
    _assert_report_formula(edited, "B2", f"SUM({body}1)", None)


def test_template_formula_length_counts_escaped_quotes() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    prefix = "=" + "1+" * 4075
    workbook.add_worksheet("Report").write("B2", formula=prefix + "LEN({{ root.n }})")
    template = ruxcel.Template.compile(workbook, render_formulas=True)

    # Act / Assert
    with pytest.raises(ValueError, match=r"Template.render: Report!B2.*formula.*8192"):
        template.render({"n": "x" * 34 + '"'})
    rendered = template.render({"n": "x" * 35})

    # Assert
    assert rendered.worksheet("Report").cell("B2").value == prefix + 'LEN("' + "x" * 35 + '")'


def test_shifted_formula_length_includes_writer_prefix() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    body = "IFS(TRUE,A9)" + "+1" * 4087
    sheet.write("B2", formula=ruxcel.Formula("=" + body, 42))
    sheet.write("A9", number=7)
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"insert_rows: Report!B2.*formula.*8192"):
        sheet.insert_rows(9)

    # Assert
    assert sheet.cell("A9").number == 7
    assert sheet.cell("B2").value == "=" + body
    _assert_report_formula(workbook.to_bytes(), "B2", "_xlfn." + body, "42")


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("table", [False, True], ids=["insert_rows", "add_table"])
@pytest.mark.parametrize("overflow", [False, True], ids=["at-limit", "too-long"])
def test_shifted_formula_length_before_row_insertion(
    opened: bool, table: bool, overflow: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    tail = "1+" * 4091 + ("11" if overflow else "1")
    formula = ruxcel.Formula("=Data!A9+" + tail, 42)
    workbook.add_worksheet("Report").write("B2", formula=formula)
    workbook.add_worksheet("Data").write("A9", number=7)
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Data")

    def insert() -> None:
        if table:
            sheet.add_table("A9:A9", ruxcel.TableSpec(name="Items", headers=["Cost"]))
        else:
            sheet.insert_rows(9)

    # Act / Assert
    if overflow:
        operation = "add_table" if table else "insert_rows"
        with pytest.raises(ValueError, match=f"{operation}: .*Report!B2.*formula.*8192"):
            insert()
    else:
        insert()

    # Assert
    expected = "Data!A9+" + tail if overflow else "Data!A10+" + tail
    data, snapshots = _report_round_trip(workbook, "B2")
    for snapshot in snapshots:
        assert snapshot["B2"].expression == "=" + expected
        assert snapshot["B2"].cache == 42
    for current in sheet, ruxcel.Workbook.open_read_bytes(data).worksheet("Data"):
        assert current.cell("A9" if overflow else "A10").number == 7
        assert len(current.tables()) == int(table and not overflow)
    _assert_report_formula(data, "B2", expected, "42")


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    "operation", ["write_matrix", "write_dataframe", "add_table", "apply_spec"]
)
@pytest.mark.parametrize("overflow", [False, True], ids=["at-limit", "too-long"])
def test_table_formula_length_after_header_escaping(
    opened: bool, operation: str, overflow: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if operation == "apply_spec":
        sheet.write_matrix("A1", [[7]], table=ruxcel.TableSpec(name="Items", headers=["Cost"]))
    else:
        sheet.write("A1", number=7)
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    header = "#" * 4088 + ("x" if overflow else "")
    spec = ruxcel.TableSpec(name="Items", headers=[header], totals={header: "sum"})

    def create_totals() -> None:
        if operation == "apply_spec":
            sheet.table("Items").apply_spec(spec)
        elif operation == "add_table":
            sheet.add_table("A1:A1", spec)
        elif operation == "write_dataframe":
            arrow = pytest.importorskip("pyarrow")
            sheet.write_dataframe("A1", arrow.table({"Cost": [7]}), table=spec)
        else:
            sheet.write_matrix("A1", [[7]], table=spec)

    # Act / Assert
    if overflow:
        with pytest.raises(ValueError, match=f"{operation}: Report!.*A3.*formula.*8192"):
            create_totals()
    else:
        create_totals()

    # Assert
    data, snapshots = _report_round_trip(workbook, "A1", "A2", "A3")
    expected = "SUBTOTAL(109,[" + "'#" * 4088 + "])"
    for snapshot in snapshots:
        if overflow:
            assert snapshot["A1"].value == ("Cost" if operation == "apply_spec" else "7")
            assert snapshot["A2"].value == ("7" if operation == "apply_spec" else "")
            assert snapshot["A3"].kind is ruxcel.CellType.EMPTY
        else:
            assert snapshot["A1"].value == header
            assert snapshot["A2"].value == "7"
            assert snapshot["A3"].expression == "=" + expected
            assert snapshot["A3"].cache is None
    for current in sheet, ruxcel.Workbook.open_read_bytes(data).worksheet("Report"):
        if overflow and operation != "apply_spec":
            assert current.tables() == []
        else:
            assert current.table("Items").spec.totals == (None if overflow else {header: "sum"})
    if overflow:
        xml = ElementTree.fromstring(table_parts(data)["xl/worksheets/sheet1.xml"])
        assert xml.find(".//{*}f") is None
    else:
        _assert_report_formula(data, "A3", expected, None)


def _formula_report(value: str | int = "{{ root.n }}") -> bytes:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_row("A1", [value, ruxcel.Formula("=A1+1", 42)])
    return workbook.to_bytes()


@pytest.mark.parametrize(
    "body",
    ["+".join(["1"] * 4097), 'LEN("}}")' + "+1" * 4092],
    ids=["arithmetic", "literal-closing-braces"],
)
def test_source_formula_length_only_checked_on_new_write(body: str) -> None:
    # Arrange
    source = replace_sheet_xml(_formula_report(), lambda xml: xml.replace("A1+1", body))
    workbook = ruxcel.Workbook.open_edit_bytes(source)
    sheet = workbook.worksheet("Report")
    formula = sheet.cell("B1").formula
    template = ruxcel.Workbook.open_template_bytes(source, render_formulas=True)

    # Act / Assert
    unchanged = workbook.to_bytes()
    with pytest.raises(ValueError, match=r"write: Report!C1.*formula.*8192"):
        sheet.write("C1", formula=formula)
    sheet.insert_rows(3)
    sheet.write("A1", number=10)
    edited = workbook.to_bytes()
    rendered = template.render({"n": 10}).to_bytes()

    # Assert
    for data in unchanged, edited, rendered:
        report = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        assert report.cell("B1").formula.expression == "=" + body
        assert report.cell("B1").formula.cached_value == 42
        assert report.cell("C1").type is ruxcel.CellType.EMPTY
        _assert_report_formula(data, "B1", body, "42")


def _with_calculation_properties(data: bytes, properties: str) -> bytes:
    def replace(xml: str) -> str:
        start = xml.index("<calcPr ")
        end = xml.index("/>", start) + 2
        return xml[:start] + properties + xml[end:]

    return replace_zip_part(data, "xl/workbook.xml", replace)


def _assert_recalculation(archive: ZipFile) -> tuple[ElementTree.Element, ElementTree.Element]:
    root = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    (settings,) = root.findall("{*}calcPr")
    assert settings.tag == "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}calcPr"
    assert settings.get("fullCalcOnLoad") == "1"
    return root, settings


def _assert_formula_report(data: bytes) -> tuple[ElementTree.Element, ElementTree.Element]:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        root, settings = _assert_recalculation(archive)
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert_formula_xml(sheet, "B1", "A1+1", "n", "42")
    report = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    assert report.cell("A1").number == 10
    assert report.cell("B1").formula.expression == "=A1+1"
    assert report.cell("B1").formula.cached_value == 42
    return root, settings


def test_new_workbook_requests_recalculation() -> None:
    # Act
    data = _formula_report(10)

    # Assert
    _assert_formula_report(data)


@pytest.mark.parametrize(
    "properties",
    ["", '<calcPr calcId="777" fullCalcOnLoad="0" forceFullCalc="0"/>'],
    ids=["absent", "disabled"],
)
def test_no_op_preserves_recalculation_settings(properties: str) -> None:
    # Arrange
    data = _with_calculation_properties(_formula_report(10), properties)
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    formula = workbook.worksheet("Report").cell("B1").formula
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert formula.cached_value == 42
    with ZipFile(BytesIO(data)) as original, ZipFile(BytesIO(saved)) as archive:
        assert sorted(archive.namelist()) == sorted(original.namelist())
        for name in original.namelist():
            assert archive.read(name) == original.read(name)


@pytest.mark.parametrize("flag", ["", ' fullCalcOnLoad="0"'], ids=["default", "disabled"])
def test_value_edit_requests_recalculation(flag: str) -> None:
    # Arrange
    data = _with_calculation_properties(
        _formula_report(),
        f'<calcPr calcId="777" calcMode="manual"{flag} forceFullCalc="0"/>',
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Report").write("A1", number=10)
    saved = workbook.to_bytes()
    workbook.commit()
    repeated = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (saved, repeated, reopened):
        _, settings = _assert_formula_report(output)
        assert settings.attrib == {
            "calcId": "777",
            "calcMode": "manual",
            "fullCalcOnLoad": "1",
            "forceFullCalc": "0",
        }


@pytest.mark.parametrize(
    ("reference", "element"),
    [
        ("&#105;", 'calcPr calcId="777" fullCalcOnLoad="0"'),
        ("&#x69;", "extLst"),
    ],
    ids=["existing-calc-pr", "before-ext-lst"],
)
def test_recalculation_resolves_namespace_references(reference: str, element: str) -> None:
    # Arrange
    uri = f"http://schemas.openxmlformats.org/spreadsheetml/2006/ma{reference}n"
    data = _with_calculation_properties(_formula_report(), f'<p:{element} xmlns:p="{uri}"/>')
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    unchanged = workbook.to_bytes()
    workbook.worksheet("Report").write("A1", number=10)
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    reopened.worksheet("Report").write_row("A1", [10])
    repeated = reopened.to_bytes()

    # Assert
    with ZipFile(BytesIO(data)) as original, ZipFile(BytesIO(unchanged)) as archive:
        assert archive.read("xl/workbook.xml") == original.read("xl/workbook.xml")
    for output in (saved, repeated):
        root, settings = _assert_formula_report(output)
        if element == "extLst":
            assert root[-2].tag == settings.tag
            assert root[-1].tag == (
                "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}extLst"
            )
        else:
            assert settings.get("calcId") == "777"
        with ZipFile(BytesIO(output)) as archive:
            assert f'xmlns:p="{uri}"'.encode() in archive.read("xl/workbook.xml")


def test_formula_edit_requests_recalculation_before_pivot_caches() -> None:
    # Arrange
    data = _with_calculation_properties(
        _sales_pivot_package(),
        '<definedNames><definedName name="Amount">Report!$A$2</definedName></definedNames>',
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Report").write("B2", formula=ruxcel.Formula("=A2+2", 53))
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (saved, reopened):
        _assert_sales_pivot(output, "Sales")
        with ZipFile(BytesIO(data)) as original, ZipFile(BytesIO(output)) as archive:
            root, _ = _assert_recalculation(archive)
            namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
            assert [item.tag for item in root[-3:]] == [
                f"{namespace}definedNames",
                f"{namespace}calcPr",
                f"{namespace}pivotCaches",
            ]
            assert root.findtext("{*}definedNames/{*}definedName") == "Report!$A$2"
            for name in (
                "xl/_rels/workbook.xml.rels",
                "xl/pivotCache/pivotCacheRecords1.xml",
                "xl/pivotTables/pivotTable1.xml",
            ):
                assert archive.read(name) == original.read(name)
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            assert_formula_xml(sheet, "B2", "A2+2", "n", "53")


_WORKSHEET_EDITS: dict[str, Callable[[ruxcel.Worksheet], ruxcel.ExcelTable | None]] = {
    "insert-rows": lambda sheet: sheet.insert_rows(3),
    "width": lambda sheet: sheet.set_column_width("A", 18),
    "height": lambda sheet: sheet.set_row_height(2, 26),
    "freeze": lambda sheet: sheet.freeze_panes(1, 0),
    "unfreeze-already-unfrozen": lambda sheet: sheet.freeze_panes(0, 0),
    "rewrite-same-values": lambda sheet: sheet.write_row("A3", [7, 3]),
    "merge": lambda sheet: sheet.merge("C1:D1"),
    "unmerge": lambda sheet: sheet.unmerge("C2:D2"),
    "clear-merged-blank": lambda sheet: sheet.cell("D2").clear(),
    "clear-range-link": lambda sheet: sheet.range("F2:G2").clear(),
    "clear-cell": lambda sheet: sheet.cell("A2").clear(),
    "clear-sheet": lambda sheet: sheet.clear(),
    "style": lambda sheet: sheet.cell("A2").set_style(ruxcel.Style(number_format="0.000")),
    "add-table": lambda sheet: sheet.add_table("B1:B2", ruxcel.TableSpec(header_first_row=True)),
    "rename-table": lambda sheet: _rename_table(sheet.table("Sales"), "Costs"),
    "delete-table": lambda sheet: sheet.table("Sales").delete(),
}


@pytest.mark.parametrize(
    "edit",
    list(_WORKSHEET_EDITS.values()),
    ids=list(_WORKSHEET_EDITS),
)
def test_worksheet_edit_requests_recalculation(
    edit: Callable[[ruxcel.Worksheet], ruxcel.ExcelTable | None],
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_matrix("A1", [["Sales", "Units"], [5, 2], [7, 3]])
    sheet.add_table("A1:A2", ruxcel.TableSpec(header_first_row=True, name="Sales"))
    sheet.merge("C2:D2")
    sheet.write("E2", link="https://example.com")
    source.add_worksheet("Report").write("A1", formula=ruxcel.Formula("=Data!A2", 5))
    data = _with_calculation_properties(source.to_bytes(), "")
    data = replace_sheet_xml(data, lambda xml: xml.replace('ref="E2" r:id', 'ref="E2:H2" r:id'))
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edit(workbook.worksheet("Data"))
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        _assert_recalculation(archive)
        report = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert_formula_xml(report, "A1", "Data!A2", "n", "5")
    formula = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report").cell("A1").formula
    assert formula.expression == "=Data!A2"
    assert formula.cached_value == 5


@pytest.mark.parametrize("value", ["{{ root.n }}", 10], ids=["placeholder", "static"])
@pytest.mark.parametrize(
    "properties",
    ["", '<calcPr fullCalcOnLoad="false" forceFullCalc="1"></calcPr>'],
    ids=["absent", "disabled"],
)
def test_render_requests_recalculation(value: str | int, properties: str) -> None:
    # Arrange
    data = _with_calculation_properties(
        _formula_report(value),
        properties + '<extLst><ext uri="custom"><calcPr fullCalcOnLoad="0"/></ext></extLst>',
    )

    def prefixed(xml: str) -> str:
        return ElementTree.tostring(
            ElementTree.fromstring(xml), encoding="unicode", short_empty_elements=False
        )

    data = replace_zip_part(data, "xl/workbook.xml", prefixed)
    template = ruxcel.Workbook.open_template_bytes(data)

    # Act
    workbook = template.render({"n": 10})
    saved = workbook.to_bytes()
    repeated = workbook.to_bytes()

    # Assert
    for output in (saved, repeated):
        root, settings = _assert_formula_report(output)
        assert settings.get("forceFullCalc") == ("1" if properties else None)
        assert root[-2].tag == settings.tag
        (extension,) = root.findall("{*}extLst/{*}ext/{*}calcPr")
        assert extension.attrib == {"fullCalcOnLoad": "0"}


@pytest.mark.parametrize(
    "cache",
    [
        pytest.param(Decimal("1.5"), id="decimal"),
        pytest.param(Decimal("NaN"), id="decimal-nan"),
        pytest.param(numpy.int64(5), id="numpy-int"),
        pytest.param(numpy.float32(0.5), id="numpy-float"),
        pytest.param(date(2026, 1, 1), id="date"),
        pytest.param(time(12), id="time"),
        pytest.param(ruxcel.Formula("=2"), id="nested-formula"),
        pytest.param(ruxcel.Link("https://example.com"), id="link"),
    ],
)
def test_formula_rejects_invalid_cache_type(
    cache: Decimal | numpy.int64 | numpy.float32 | date | time | ruxcel.Formula | ruxcel.Link,
) -> None:
    # Act / Assert
    with pytest.raises(TypeError, match=r"^Formula:"):
        ruxcel.Formula("=1", cached_value=cache)  # type: ignore[arg-type]  # invalid cache


@pytest.mark.parametrize("cache", [float("nan"), float("inf"), 1234567890123456, 1.234567890123456])
def test_formula_rejects_invalid_cached_number(cache: float) -> None:
    # Act / Assert
    with pytest.raises(ValueError, match=r"^Formula:"):
        ruxcel.Formula("=1", cached_value=cache)


def test_formula_rejects_spoofed_excel_error_cache() -> None:
    # Arrange
    class FakeError:
        __class__ = ruxcel.ExcelError  # type: ignore[assignment]  # spoofed type
        value = "#N/A"

    cache = FakeError()

    # Act / Assert
    with pytest.raises(TypeError, match=r"^Formula:"):
        ruxcel.Formula("=1", cached_value=cache)  # type: ignore[arg-type]  # invalid cache


def test_formula_cache_accepts_scalar_subclasses() -> None:
    # Arrange
    class Label(str):
        pass

    class Count(int):
        pass

    class Price(float):
        pass

    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    values: dict[str, str | float] = {
        "A1": Label("001"),
        "B1": Count(42),
        "C1": Price(1.25),
        "D1": 7,
    }
    expected: dict[str, str | float] = {"A1": "001", "B1": 42.0, "C1": 1.25, "D1": 7.0}

    # Act
    formulas = {address: ruxcel.Formula("=1", value) for address, value in values.items()}
    for address, formula in formulas.items():
        sheet.write(address, formula=formula)
    pending = {address: sheet.cell(address).formula for address in values}
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert_formula_xml(xml, "A1", "1", "str", "001")
    assert_formula_xml(xml, "B1", "1", "n", "42")
    assert_formula_xml(xml, "C1", "1", "n", "1.25")
    assert_formula_xml(xml, "D1", "1", "n", "7")
    for address, value in expected.items():
        for result in (
            formulas[address],
            pending[address],
            sheet.cell(address).formula,
            restored.cell(address).formula,
        ):
            assert result.has_cached_value
            assert type(result.cached_value) is type(value)
            assert result.cached_value == value


@_formula_cache_cases
def test_write_preserves_formula_cache(
    cache: str | float | bool | ruxcel.ExcelError | None, kind: str, value: str | None
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    formula = ruxcel.Formula("=1", cache)

    # Act
    sheet.write("A1", formula=formula)
    sheet.write("B1", formula="=2")
    readings = [(sheet.cell("A1").formula, sheet.cell("B1").formula)]
    workbook.commit()
    readings.append((sheet.cell("A1").formula, sheet.cell("B1").formula))
    created = workbook.to_bytes()
    edited = ruxcel.Workbook.open_edit_bytes(created)
    report = edited.worksheet("Report")
    report.write("A1", formula="=2")
    report.write("B1", formula=formula)
    readings.append((report.cell("B1").formula, report.cell("A1").formula))
    edited.commit()
    readings.append((report.cell("B1").formula, report.cell("A1").formula))
    changed = edited.to_bytes()
    repeated = edited.to_bytes()
    saved = ruxcel.Workbook.open_edit_bytes(changed).to_bytes()

    # Assert
    for data, typed, plain in (
        (created, "A1", "B1"),
        (changed, "B1", "A1"),
        (repeated, "B1", "A1"),
        (saved, "B1", "A1"),
    ):
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert_formula_xml(xml, typed, "1", kind, value)
        assert xml.findtext(f".//{{*}}c[@r='{plain}']/{{*}}f") == "2"
        assert xml.find(f".//{{*}}c[@r='{plain}']/{{*}}v") is None

        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        readings.append((restored.cell(typed).formula, restored.cell(plain).formula))

    for result, uncached in readings:
        assert result.expression == "=1"
        assert result.has_cached_value is (cache is not None)
        assert type(result.cached_value) is type(cache)
        assert result.cached_value == cache
        assert uncached.expression == "=2"
        assert uncached.has_cached_value is False
        assert uncached.cached_value is None


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@_formula_cache_cases
def test_fill_preserves_formula_cache(
    opened: bool,
    cache: str | float | bool | ruxcel.ExcelError | None,
    kind: str,
    value: str | None,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", formula=ruxcel.Formula("=0", "old"))
    sheet.write("C2", formula=ruxcel.Formula("=0", "old"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    formula = ruxcel.Formula("=E3+1", cache)
    addresses = ("A1", "B1", "A2", "B2", "C1", "D1", "C2", "D2")

    # Act
    sheet.fill_range("A1:B2", value=formula)
    sheet.range("C1:D2").fill(formula)
    readings = [sheet.cell(address).formula for address in addresses]
    pending = workbook.to_bytes()
    workbook.commit()
    readings.extend(sheet.cell(address).formula for address in addresses)
    committed = workbook.to_bytes()

    # Assert
    for data in pending, committed:
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        for address in addresses:
            assert_formula_xml(xml, address, "E3+1", kind, value)
            readings.append(restored.cell(address).formula)

    for result in readings:
        assert result.expression == "=E3+1"
        assert result.has_cached_value is (cache is not None)
        assert type(result.cached_value) is type(cache)
        assert result.cached_value == cache


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_overlapping_formula_fills_keep_only_the_last_cache(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("E1", formula=ruxcel.Formula("=0", "original"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    sheet.fill_range("A1:E1", value=ruxcel.Formula("=H1", "first"))
    sheet.range("B1:F1").fill(ruxcel.Formula("=I1", "second"))
    sheet.fill_range("C1:C1", value=ruxcel.Formula("=I1"))
    sheet.range("D1:D1").fill(9)
    sheet.range("E1:E1").clear()
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    for current in sheet, restored:
        assert current.cell("A1").formula.cached_value == "first"
        for address in ("B1", "F1"):
            result = current.cell(address).formula
            assert result.expression == "=I1"
            assert result.cached_value == "second"
        assert current.cell("C1").formula.expression == "=I1"
        assert current.cell("C1").formula.has_cached_value is False
        assert current.cell("D1").number == 9
        assert current.cell("E1").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.find(".//{*}c[@r='C1']/{*}v") is None
    assert xml.find(".//{*}c[@r='D1']/{*}f") is None
    assert xml.find(".//{*}c[@r='E1']") is None


@pytest.mark.parametrize(
    ("expression", "number"),
    [
        ("<![CDATA[1+2]]>", "<![CDATA[12]]>"),
        ("1<![CDATA[+]]>2", "1<![CDATA[2]]>"),
    ],
    ids=["whole", "split"],
)
def test_read_worksheet_cdata(tmp_path: Path, expression: str, number: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="shared")
    cells = (
        f'<c r="B1"><f>{expression}</f><v><![CDATA[3]]></v></c>'
        f'<c r="C1"><v>{number}</v></c>'
        '<c r="D1" t="b"><v><![CDATA[0]]></v></c>'
        '<c r="E1" t="inlineStr"><is><t>in<![CDATA[line]]></t></is></c>'
        '<c r="F1" t="str"><f>&quot;A&amp;<![CDATA[<É> &amp; _x0041_]]>&quot;</f>'
        "<v>A&amp;<![CDATA[<É> &amp; _x005F_]]>x0041_</v></c>"
    )
    data = replace_sheet_xml(
        workbook.to_bytes(), lambda xml: xml.replace("</row>", cells + "</row>")
    )
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)
    config = ruxcel.BatchConfig(end_column="F")

    # Act
    opened = (
        ruxcel.Workbook.open_read_bytes(data),
        ruxcel.Workbook.open_read(path),
        ruxcel.Workbook.open_edit_bytes(data),
        ruxcel.Workbook.open_edit(path),
    )
    streamed: list[tuple[ruxcel.BatchCell, ...]] = []
    for source in (data, path):
        with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
            streamed.append(next(batches).rows[0])

    # Assert
    expected = "A&<É> &amp; _x0041_"
    sheets = [book.worksheet("Report") for book in opened]
    rows = [tuple(sheet.cell(f"{col}1") for col in "ABCDEF") for sheet in sheets]
    all_rows: tuple[tuple[ruxcel.Cell | ruxcel.BatchCell, ...], ...] = (*rows, *streamed)
    for shared, formula, numeric, boolean, inline, text in all_rows:
        assert shared.value == "shared"
        assert formula.type is ruxcel.CellType.FORMULA
        assert numeric.type is ruxcel.CellType.NUMBER
        assert numeric.number == 12
        assert boolean.type is ruxcel.CellType.BOOLEAN
        assert boolean.boolean is False
        assert inline.value == "inline"
        assert text.type is ruxcel.CellType.FORMULA
    for row in rows:
        assert row[1].formula.expression == "=1+2"
        assert row[1].formula.cached_value == 3
        assert row[5].formula.expression == f'="{expected}"'
        assert row[5].formula.cached_value == expected
    for batch_row in streamed:
        assert batch_row[1].formula == "=1+2"
        assert batch_row[1].cached_value == "3"
        assert batch_row[5].formula == f'="{expected}"'
        assert batch_row[5].cached_value == expected


def _worksheet_with_cdata_formula(text: str) -> bytes:
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", number=1)
    literal = text.replace('"', '""')
    cell = f'<c r="B1" t="str"><f><![CDATA["{literal}"]]></f><v><![CDATA[{text}]]></v></c>'
    return replace_sheet_xml(
        workbook.to_bytes(), lambda xml: xml.replace("</row>", cell + "</row>")
    )


@pytest.mark.parametrize(
    "text",
    ["<mergeCells></mergeCells>", '<mergeCells><mergeCell ref="E1:F1"/></mergeCells>'],
    ids=["empty", "range"],
)
def test_worksheet_cdata_never_creates_merges(text: str) -> None:
    # Arrange
    data = _worksheet_with_cdata_formula(text)
    edit = ruxcel.Workbook.open_edit_bytes(data)
    expression = '="' + text.replace('"', '""') + '"'

    # Act
    edit.worksheet("Report").write("C1", number=7)
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (saved, repeated):
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.find("{*}mergeCells") is None
        assert xml.findtext(".//{*}c[@r='B1']/{*}f") == expression[1:]
        assert xml.findtext(".//{*}c[@r='B1']/{*}v") == text
        sheet = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        assert sheet.cell("B1").formula.expression == expression
        assert sheet.cell("B1").formula.cached_value == text
        assert sheet.cell("C1").number == 7


@pytest.mark.parametrize("text", ["<hyperlinks/>", "</worksheet>"])
def test_worksheet_cdata_survives_merge_and_unmerge(text: str) -> None:
    # Arrange
    data = _worksheet_with_cdata_formula(text)
    edit = ruxcel.Workbook.open_edit_bytes(data)
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

    # Act
    edit.worksheet("Report").merge("E1:F1")
    merged = edit.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(merged)
    reopened.worksheet("Report").unmerge("E1:F1")
    unmerged = reopened.to_bytes()

    # Assert
    for package, has_merge in ((merged, True), (unmerged, False)):
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            xml = archive.read("xl/worksheets/sheet1.xml")
        assert f'<f><![CDATA["{text}"]]></f><v><![CDATA[{text}]]></v>'.encode() in xml
        root = ElementTree.fromstring(xml)
        if has_merge:
            tags = [element.tag for element in root]
            assert tags.index(main + "sheetData") < tags.index(main + "mergeCells")
            assert tags.index(main + "mergeCells") < tags.index(main + "pageMargins")
            (merge,) = root.findall(f"{main}mergeCells/{main}mergeCell")
            assert merge.get("ref") == "E1:F1"
        else:
            assert root.find(main + "mergeCells") is None


def test_worksheet_merges_ignore_foreign_and_nested_elements() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    foreign = (
        '<x:mergeCells><x:mergeCell ref="A1:B1"/></x:mergeCells>'
        '<mergeCells><mergeCell ref="A2:B2"/></mergeCells>'
    )
    nested = (
        '<m:extLst><m:ext uri="abc"><m:mergeCells><m:mergeCell ref="C1:D1"/>'
        "</m:mergeCells></m:ext></m:extLst>"
    )
    xml = (
        f'<m:worksheet xmlns:m="{main}" xmlns:x="urn:other"><m:sheetData/>{foreign}'
        '<m:mergeCells count="1"><m:mergeCell ref="E1:F1"></m:mergeCell></m:mergeCells>'
        f"{nested}</m:worksheet>"
    )
    data = replace_sheet_xml(workbook.to_bytes(), lambda _: xml)
    edit = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edit.worksheet("Report").merge("G1:H1")
    saved = edit.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        output = archive.read("xl/worksheets/sheet1.xml")
    assert foreign.encode() in output
    assert nested.encode() in output
    (merges,) = ElementTree.fromstring(output).findall(f"{{{main}}}mergeCells")
    assert merges.get("count") == "2"
    references = [cell.get("ref") for cell in merges.findall(f"{{{main}}}mergeCell")]
    assert references == ["E1:F1", "G1:H1"]


def _assert_cdata_formula(data: bytes, text: str) -> tuple[ElementTree.Element, ruxcel.Worksheet]:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml")
    literal = '"' + text.replace('"', '""') + '"'
    assert f"<f><![CDATA[{literal}]]></f><v><![CDATA[{text}]]></v>".encode() in xml
    sheet = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    assert sheet.cell("B1").formula.expression == "=" + literal
    assert sheet.cell("B1").formula.cached_value == text
    return ElementTree.fromstring(xml), sheet


@pytest.mark.parametrize("with_pivot", [False, True])
def test_worksheet_cdata_ignores_pivot_part(with_pivot: bool) -> None:
    # Arrange
    text = '<pivotTablePart r:id="rId1"/>'
    data = _worksheet_with_cdata_formula(text)
    if with_pivot:
        source = ruxcel.Workbook.open_edit_bytes(data)
        source.add_worksheet("Pivot")
        data = _with_pivot_package(
            source.to_bytes(), source='sheet="Report" ref="A1:B1"', output_sheet=2
        )

    # Act
    edit = ruxcel.Workbook.open_edit_bytes(data)
    edit.worksheet("Report").write("C1", number=7)
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (data, saved, repeated):
        root, _ = _assert_cdata_formula(output, text)
        assert root.find("{*}pivotTableParts") is None
        with ZipFile(BytesIO(output)) as archive:
            assert ("xl/pivotTables/pivotTable1.xml" in archive.namelist()) is with_pivot
            if with_pivot:
                pivot = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
                assert len(pivot.findall("{*}pivotTableParts/{*}pivotTablePart")) == 1


@pytest.mark.parametrize(
    "text",
    ['<tablePart r:id="rId1"/>', "<tableParts></tableParts>"],
    ids=["duplicate", "container"],
)
def test_worksheet_cdata_preserves_table_references(text: str) -> None:
    # Arrange
    edit = ruxcel.Workbook.open_edit_bytes(_worksheet_with_cdata_formula(text))
    spec = ruxcel.TableSpec(header_first_row=True, name="Orders")
    relationship = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

    # Act
    edit.worksheet("Report").write_matrix("G1", [["Units"], [1]], table=spec)
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (saved, repeated):
        root, sheet = _assert_cdata_formula(output, text)
        (parts,) = root.findall("{*}tableParts")
        assert parts.get("count") == "1"
        (reference,) = parts.findall("{*}tablePart")
        assert reference.get(relationship) == "rId1"
        assert [table.name for table in sheet.tables()] == ["Orders"]


def _orders_table_with_cdata(text: str) -> bytes:
    source = ruxcel.Workbook.open_edit_bytes(_worksheet_with_cdata_formula(text))
    source.worksheet("Report").write_matrix(
        "G1", [["Units"], [1]], table=ruxcel.TableSpec(header_first_row=True, name="Orders")
    )
    return source.to_bytes()


def test_worksheet_cdata_survives_table_delete() -> None:
    # Arrange
    text = '<tableParts><tablePart r:id="rId1"/></tableParts>'
    edit = ruxcel.Workbook.open_edit_bytes(_orders_table_with_cdata(text))

    # Act
    edit.worksheet("Report").table("Orders").delete()
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (saved, repeated):
        root, sheet = _assert_cdata_formula(output, text)
        with ZipFile(BytesIO(output)) as archive:
            assert "xl/tables/table1.xml" not in archive.namelist()
        assert root.find("{*}tableParts") is None
        assert sheet.tables() == []


@pytest.mark.parametrize("prefixed", [False, True])
def test_worksheet_cdata_keeps_neighboring_table_without_count(prefixed: bool) -> None:
    # Arrange
    text = '<tablePart r:id="rId1"/>'
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    start = f'<m:tableParts xmlns:m="{main}">' if prefixed else "<tableParts>"
    end = "</m:tableParts>" if prefixed else "</tableParts>"
    data = replace_sheet_xml(
        _orders_table_with_cdata(text),
        lambda xml: xml.replace('<tableParts count="1">', start).replace("</tableParts>", end),
    )
    edit = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edit.worksheet("Report").write_matrix(
        "I1", [["Units"], [2]], table=ruxcel.TableSpec(header_first_row=True, name="Stock")
    )
    added = edit.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(added)
    reopened.worksheet("Report").table("Orders").delete()
    saved = reopened.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    with ZipFile(BytesIO(data)) as archive:
        original = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    (original_parts,) = original.findall(f"{{{main}}}tableParts")
    assert "count" not in original_parts.attrib
    for output, names in ((added, ["Orders", "Stock"]), (saved, ["Stock"]), (repeated, ["Stock"])):
        root, sheet = _assert_cdata_formula(output, text)
        (parts,) = root.findall(f"{{{main}}}tableParts")
        assert parts.get("count") == str(len(names))
        assert len(parts.findall(f"{{{main}}}tablePart")) == len(names)
        assert [table.name for table in sheet.tables()] == names
        assert sheet.cell("I2").number == 2


def test_edit_preserves_worksheet_cdata_and_shared_formula() -> None:
    # Arrange
    anchor = "C<![CDATA[1+]]>1</f><v>1<![CDATA[3]]></v>"
    number = '<c r="C1"><v><![CDATA[12]]></v></c>'
    data = replace_sheet_xml(
        _shared_formula_pair("=C1+1", "B1"),
        lambda xml: xml.replace("C1+1</f>", anchor).replace("</row>", number + "</row>"),
    )
    edit = ruxcel.Workbook.open_edit_bytes(data)
    config = ruxcel.BatchConfig(end_column="C")

    # Act
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        row = next(batches).rows[0]
    edit.worksheet("Report").write("D1", number=42)
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    assert row[0].formula == "=C1+1"
    assert row[0].cached_value == "13"
    assert row[1].formula == "=D1+1"
    assert row[2].number == 12
    for output in (saved, repeated):
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = archive.read("xl/worksheets/sheet1.xml")
        assert anchor.encode() in xml
        assert number.encode() in xml
        assert ElementTree.fromstring(xml).findtext(".//{*}c[@r='D1']/{*}v") == "42"
        sheet = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        assert sheet.cell("A1").formula.expression == "=C1+1"
        assert sheet.cell("A1").formula.cached_value == 13
        assert sheet.cell("B1").formula.expression == "=D1+1"
        assert sheet.cell("C1").number == 12


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    "expression",
    [
        '="_x0041_"',
        '="A\rB"',
        '="_x000D_\r&#xD;"',
        "=1+{{ root.f }}",
        "{{ root.f }}+1",
        "={1,2}",
        "{1,2}+1",
        "=SUM({1,2})",
        pytest.param('="A""<x>&\r\n"&{"α","β"}', id="escaped-array"),
    ],
)
def test_formula_decodes_only_the_cached_spreadsheet_text(opened: bool, expression: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    cache = "a\x01b\r_x0041_ &amp;"
    body = expression.removeprefix("=")

    # Act
    workbook.worksheet("Report").write("A1", formula=ruxcel.Formula(expression, cache))
    saved = workbook.to_bytes()
    resaved = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for data in saved, resaved:
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.findtext(".//{*}c[@r='A1']/{*}f") == body
        assert xml.findtext(".//{*}c[@r='A1']/{*}v") == "a_x0001_b\r_x005F_x0041_ &amp;"
        formula = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1").formula
        assert formula.expression == "=" + body
        assert formula.cached_value == cache
        with ruxcel.scan_batches(
            data, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
        ) as batches:
            cell = next(batches).rows[0][0]
        assert cell.formula == "=" + body
        assert cell.cached_value == cache


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("invalid", ["\x01", "\ufffe", "\uffff"])
def test_formula_rejects_invalid_xml_characters_on_save(
    tmp_path: Path, opened: bool, invalid: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("B3", text="before")
    original = workbook.to_bytes()
    path = tmp_path / "report.xlsx"
    path.write_bytes(original)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(original)
    sheet = workbook.worksheet("Report")
    expression = f'="A{invalid}B"'
    sheet.write("B3", formula=expression)

    # Act / Assert
    with pytest.raises(ValueError, match=r"to_bytes.*Report!B3.*formula.*XML"):
        workbook.to_bytes()
    with pytest.raises(ValueError, match=r"save.*Report!B3.*formula.*XML"):
        workbook.save(path)
    assert path.read_bytes() == original
    assert sheet.cell("B3").formula.expression == expression
    sheet.write("B3", formula="=1")
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())
    assert restored.worksheet("Report").cell("B3").formula.expression == "=1"


def test_formula_preserves_cached_value_states() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    sheet_data = (
        "<sheetData>"
        '<row r="1"><c r="A1"><f>1+1</f><v>2</v></c></row>'
        '<row r="2"><c r="A2"><f>""</f><v></v>\n</c></row>'
        '<row r="3"><c r="A3"><f>1+2</f></c></row>'
        '<row r="4"><c r="A4" t="str"><f>"text"</f><v>cached text</v>\n</c></row>'
        '<row r="5"><c r="A5" t="b"><f>TRUE</f><v>1</v></c></row>'
        '<row r="6"><c r="A6" t="e"><f>NA()</f><v>#N/A</v></c></row>'
        "</sheetData>"
    )
    cached = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace('<dimension ref="A1"/>', '<dimension ref="A1:A6"/>').replace(
            "<sheetData/>", sheet_data
        ),
    )

    # Act
    opened = ruxcel.Workbook.open_read_bytes(cached).worksheet("Report")

    # Assert
    number = opened.cell("A1").formula
    empty = opened.cell("A2").formula
    missing = opened.cell("A3").formula
    assert number.expression == "=1+1"
    assert number.cached_value == 2
    assert number.has_cached_value is True
    assert empty.cached_value == ""
    assert empty.has_cached_value is True
    assert missing.cached_value is None
    assert missing.has_cached_value is False
    assert opened.cell("A4").formula.cached_value == "cached text"
    assert opened.cell("A5").formula.cached_value is True
    assert opened.cell("A6").formula.cached_value is ruxcel.ExcelError.NA

    edited = ruxcel.Workbook.open_edit_bytes(cached).worksheet("Report")
    edited.write("A1", formula="=3+3")
    assert edited.cell("A1").formula.cached_value is None
    assert edited.cell("A1").formula.has_cached_value is False


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_worksheet_names_preserve_xml_whitespace_and_literal_codes(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    names = ["A\tB", "A\rB", "A\nB", "_x0041_", "A&#xD;B"]

    # Act
    for index, name in enumerate(names, 1):
        workbook.add_worksheet(name).write("A1", number=index)
    saved = workbook.to_bytes()
    resaved = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for data in saved, resaved:
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        sheets = xml.findall("{*}sheets/{*}sheet")
        assert [sheet.attrib["name"] for sheet in sheets] == ["Report", *names]
        restored = ruxcel.Workbook.open_read_bytes(data)
        for index, name in enumerate(names, 1):
            assert restored.worksheet(name).cell("A1").number == index
            with ruxcel.scan_batches(
                data, sheet=name, config=ruxcel.BatchConfig(end_column="A")
            ) as batches:
                assert next(batches).rows[0][0].number == index


def test_open_edit_add_worksheets_preserves_source_package(tmp_path: Path) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_matrix(
        "A1",
        [["Amount"], [1]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    report.write("C2", number=12, style=ruxcel.Style(number_format="0.000"))
    source.add_worksheet("Pivot").write("E2", text="Summary")
    original = _with_pivot_package(source.to_bytes(), source='name="Sales"', output_sheet=2)
    original = _rename_worksheet_part(
        original, target="/xl/worksheets/sheet3.xml", part="xl/worksheets/sheet3.xml"
    )
    original = replace_zip_part(
        original,
        "xl/workbook.xml",
        lambda xml: xml.replace('sheetId="2"', 'sheetId="4"'),
    )
    path = tmp_path / "report.xlsx"
    path.write_bytes(original)
    edited = ruxcel.Workbook.open_edit(path)

    # Act
    edited.add_worksheet("Empty")
    extra = edited.add_worksheet('Q4 & "Q1"')
    extra.write("A1", link="https://example.com")
    edited.save(path)
    first = path.read_bytes()
    edited.save(path)
    reopened = ruxcel.Workbook.open_read(path)
    reedited = ruxcel.Workbook.open_edit(path).to_bytes()

    # Assert
    assert reopened.worksheet("Report").cell("C2").number == 12
    assert reopened.worksheet("Report").cell("C2").style.number_format == "0.000"
    assert reopened.worksheet("Pivot").cell("E2").value == "Summary"
    assert reopened.worksheet("Empty").cell("A1").type is ruxcel.CellType.EMPTY
    assert reopened.worksheet('Q4 & "Q1"').cell("A1").link.url == "https://example.com"
    for data in (first, path.read_bytes(), reedited):
        assert_package_relationships(data)
        with ZipFile(BytesIO(original)) as before, ZipFile(BytesIO(data)) as after:
            assert len(after.namelist()) == len(set(after.namelist()))
            assert set(before.namelist()) <= set(after.namelist())
            for part in (
                "xl/styles.xml",
                "xl/tables/table1.xml",
                "xl/pivotTables/pivotTable1.xml",
                "xl/pivotCache/pivotCacheRecords1.xml",
            ):
                assert after.read(part) == before.read(part)
            assert b"<sortState " in after.read("xl/tables/table1.xml")
            cache = ElementTree.fromstring(after.read("xl/pivotCache/pivotCacheDefinition1.xml"))
            assert cache.get("refreshOnLoad") == "1"
            _assert_added_worksheet_parts(after)


def _assert_added_worksheet_parts(archive: ZipFile) -> None:
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
    sheets = workbook.findall("{*}sheets/{*}sheet")
    assert [sheet.attrib["name"] for sheet in sheets] == ["Report", "Pivot", "Empty", 'Q4 & "Q1"']
    assert len({int(sheet.attrib["sheetId"]) for sheet in sheets}) == 4
    assert [(sheet.get("sheetId"), sheet.get(f"{{{rel}}}id")) for sheet in sheets[:2]] == [
        ("1", "rId1"),
        ("4", "rId2"),
    ]
    relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    by_id = {item.attrib["Id"]: item for item in relationships}
    assert by_id["rId1"].get("Target") == "worksheets/reports/custom.xml"
    assert by_id["rId2"].get("Target") == "/xl/worksheets/sheet3.xml"
    assert by_id["rId99"].get("Target") == "pivotCache/pivotCacheDefinition1.xml"
    content_types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
    targets: set[str] = set()
    for sheet in sheets:
        relationship = by_id[sheet.attrib[f"{{{rel}}}id"]]
        assert relationship.get("Type") == f"{rel}/worksheet"
        part = normpath(join("/xl", relationship.attrib["Target"]))
        targets.add(part)
        overrides = content_types.findall(f"{{*}}Override[@PartName='{part}']")
        assert len(overrides) == 1
        assert overrides[0].get("ContentType") == (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"
        )
        root = ElementTree.fromstring(archive.read(part.lstrip("/")))
        assert root.find("{*}sheetData") is not None
    assert len(targets) == 4


@pytest.mark.parametrize(
    "part",
    [
        "xl/workbook.xml",
        "xl/_rels/workbook.xml.rels",
        "[Content_Types].xml",
        "xl/worksheets/sheet1.xml",
        "xl/worksheets/_rels/sheet1.xml.rels",
    ],
)
def test_open_edit_add_worksheet_with_utf8_bom(part: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Source")
    report.write("A1", text="Original")
    report.write("B1", link="https://example.com/old")
    original = replace_zip_part(source.to_bytes(), part, lambda xml: "\ufeff" + xml)
    edited = ruxcel.Workbook.open_edit_bytes(original)

    # Act
    edited.add_worksheet("Extra").write("A1", number=2)
    edited.worksheet("Source").write("C1", link="https://example.com/new")
    saved = edited.to_bytes()

    # Assert
    with ZipFile(BytesIO(saved)) as archive:
        xml = archive.read(part)
        assert xml.startswith(b"\xef\xbb\xbf")
        ElementTree.fromstring(xml)
    assert_package_relationships(saved)
    reopened = ruxcel.Workbook.open_read_bytes(saved)
    assert reopened.worksheet("Extra").cell("A1").number == 2
    assert reopened.worksheet("Source").cell("A1").value == "Original"
    assert reopened.worksheet("Source").cell("B1").link.url == "https://example.com/old"
    assert reopened.worksheet("Source").cell("C1").link.url == "https://example.com/new"


def _with_utf16_package_relationships(encoding: str, relationship: str = "") -> bytes:
    source = ruxcel.Workbook.new()
    source.add_worksheet("Source").write("A1", text="Original")
    output = BytesIO()
    with ZipFile(BytesIO(source.to_bytes())) as before, ZipFile(output, "w") as after:
        for name in before.namelist():
            contents = before.read(name)
            if name == "_rels/.rels":
                xml = contents.decode().replace("UTF-8", "UTF-16")
                xml = xml.replace("</Relationships>", f"<!--É-->{relationship}</Relationships>")
                contents = ("\ufeff" + xml).encode(encoding)
            after.writestr(name, contents)
    return output.getvalue()


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_utf16_relationship_depth_limit(encoding: str) -> None:
    # Arrange
    extension = '<a xmlns="urn:test">' + "<b>" * 14 + "<c/>" + "</b>" * 14 + "</a>"
    data = _with_utf16_package_relationships(encoding, extension)
    exact = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=17))
    lower = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data, exact)

    # Assert
    assert opened.worksheet("Source").cell("A1").value == "Original"

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: XML exceeds nesting depth limit$"):
        ruxcel.Workbook.open_read_bytes(data, lower)


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_open_edit_add_worksheet_preserves_utf16_relationships(encoding: str) -> None:
    # Arrange
    data = _with_utf16_package_relationships(encoding)
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.add_worksheet("Extra").write("A1", number=2)
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    assert restored.worksheet("Source").cell("A1").value == "Original"
    assert restored.worksheet("Extra").cell("A1").number == 2
    assert_package_relationships(saved)
    with ZipFile(BytesIO(data)) as original, ZipFile(BytesIO(saved)) as result:
        assert result.read("_rels/.rels") == original.read("_rels/.rels")


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_open_edit_add_worksheet_rejects_dangling_utf16_relationship(encoding: str) -> None:
    # Arrange
    missing = "xl/worksheets/sheet2.xml"
    relationship = f'<Relationship Id="rId20" Type="urn:custom" Target="{missing}"/>'
    data = _with_utf16_package_relationships(encoding, relationship)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.add_worksheet("Extra")

    # Act / Assert
    with pytest.raises(OSError, match=r"^to_bytes:") as error:
        edited.to_bytes()

    # Assert
    assert "_rels/.rels" in str(error.value)
    assert missing in str(error.value)
    assert "Extra" in str(error.value)


@pytest.mark.parametrize(
    ("source_part", "id_attribute"),
    [
        ("xl/tables/TABLE1.xml", 'id="1"'),
        ("xl/Tables/custom.xml", 'id="1"'),
        ("xl/tables/table1.xml", "id='&#49;'"),
    ],
    ids=["case-insensitive-path", "custom-path", "escaped-id"],
)
def test_open_edit_add_worksheet_preserves_table_identity(
    source_part: str, id_attribute: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Source").write_matrix(
        "A1", [["Amount"], [1]], table=ruxcel.TableSpec(header_first_row=True, name="Sales")
    )
    output = BytesIO()
    with ZipFile(BytesIO(workbook.to_bytes())) as before, ZipFile(output, "w") as after:
        for name in before.namelist():
            contents = before.read(name)
            if name == "xl/tables/table1.xml":
                name = source_part
                contents = contents.replace(b'id="1"', id_attribute.encode())
            elif name == "[Content_Types].xml":
                contents = contents.replace(b"/xl/tables/table1.xml", f"/{source_part}".encode())
            elif name == "xl/worksheets/_rels/sheet1.xml.rels":
                contents = contents.replace(b"../tables/table1.xml", f"/{source_part}".encode())
            after.writestr(name, contents)
    edited = ruxcel.Workbook.open_edit_bytes(output.getvalue())

    # Act
    edited.add_worksheet("Extra").write_matrix(
        "B1", [["Total"], [2]], table=ruxcel.TableSpec(header_first_row=True, name="Revenue")
    )
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    assert restored.worksheet("Source").table("Sales").spec.headers == ["Amount"]
    assert restored.worksheet("Extra").table("Revenue").spec.headers == ["Total"]
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        assert len({name.lower() for name in archive.namelist()}) == len(archive.namelist())
        types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
        parts = [
            item.attrib["PartName"].lstrip("/")
            for item in types
            if item.attrib["ContentType"].endswith(".table+xml")
        ]
        assert len(parts) == 2
        tables = {name: ElementTree.fromstring(archive.read(name)) for name in parts}
        assert tables[source_part].get("displayName") == "Sales"
        assert tables[source_part].get("id") == "1"
        assert len({int(table.attrib["id"]) for table in tables.values()}) == 2


@pytest.mark.parametrize(
    "missing",
    ["xl/worksheets/sheet2.xml", "xl/worksheets/_rels/sheet2.xml.rels", "xl/tables/table1.xml"],
)
@pytest.mark.parametrize(
    ("part", "closing_tag", "reference"),
    [
        (
            "[Content_Types].xml",
            "</Types>",
            '<Override ContentType="application/xml" PartName="/{missing}"/>',
        ),
        (
            "xl/_rels/workbook.xml.rels",
            "</Relationships>",
            (
                '<Relationship Id="rId20" Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/worksheet" Target="../xl/./{target}"/>'
            ),
        ),
        (
            "_rels/.rels",
            "</Relationships>",
            '<Relationship Id="rId20" Type="urn:custom" Target="{missing}"/>',
        ),
        (
            "xl/worksheets/_rels/sheet1.xml.rels",
            "</Relationships>",
            (
                '<Relationship Id="rId20" Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/table" Target="../{target}"/>'
            ),
        ),
    ],
    ids=["override", "workbook", "package", "worksheet"],
)
def test_open_edit_add_worksheet_rejects_dangling_reference(
    part: str, closing_tag: str, reference: str, missing: str, tmp_path: Path
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Source").write("A1", link="https://example.com")
    reference = reference.format(missing=missing, target=missing.removeprefix("xl/"))
    data = replace_zip_part(
        workbook.to_bytes(), part, lambda xml: xml.replace(closing_tag, reference + closing_tag)
    )
    path = tmp_path / "source.xlsx"
    path.write_bytes(data)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    extra = edited.add_worksheet("Extra")
    if missing != "xl/worksheets/sheet2.xml":
        extra.write_matrix(
            "A1", [["Amount"], [2]], table=ruxcel.TableSpec(header_first_row=True, name="Sales")
        )

    # Act / Assert
    with pytest.raises(OSError, match=r"^to_bytes:") as serialization:
        edited.to_bytes()
    with pytest.raises(OSError, match=r"^save:") as save:
        edited.save(path)

    # Assert
    assert str(path) in str(save.value)
    assert path.read_bytes() == data
    assert list(tmp_path.iterdir()) == [path]
    for error in (serialization, save):
        assert part in str(error.value)
        assert missing in str(error.value)
        assert "Extra" in str(error.value)


def test_open_edit_add_worksheet_preserves_external_target_matching_new_part() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Source").write("A1", link="https://example.com")
    part = "xl/worksheets/_rels/sheet1.xml.rels"
    data = replace_zip_part(
        workbook.to_bytes(), part, lambda xml: xml.replace("https://example.com", "sheet2.xml")
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.add_worksheet("Extra")
    saved = edited.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        assert "xl/worksheets/sheet2.xml" in archive.namelist()
        (relationship,) = ElementTree.fromstring(archive.read(part))
        assert relationship.get("Target") == "sheet2.xml"
        assert relationship.get("TargetMode") == "External"


def test_open_edit_add_worksheet_registers_relationship_content_type() -> None:
    # Arrange
    mime = "application/vnd.openxmlformats-package.relationships+xml"
    source = ruxcel.Workbook.new()
    source.add_worksheet("Source").write("A1", text="Keep")
    data = replace_zip_part(
        source.to_bytes(),
        "[Content_Types].xml",
        lambda xml: xml.replace(
            f'<Default Extension="rels" ContentType="{mime}"/>',
            f'<Override PartName="/_rels/.rels" ContentType="{mime}"/>'
            f'<Override PartName="/xl/_rels/workbook.xml.rels" ContentType="{mime}"/>',
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.add_worksheet("Extra").write("A1", link="https://example.com")
    saved = edited.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(data)) as original, ZipFile(BytesIO(saved)) as result:
        added = set(result.namelist()) - set(original.namelist())
        (part,) = [item for item in added if item.endswith(".rels")]
        types = ElementTree.fromstring(result.read("[Content_Types].xml"))
        declared = [
            item.get("ContentType")
            for item in types
            if item.get("Extension") == "rels" or item.get("PartName") == f"/{part}"
        ]
        assert declared == [mime]
    restored = ruxcel.Workbook.open_read_bytes(saved)
    assert restored.worksheet("Extra").cell("A1").link.url == "https://example.com"


@pytest.mark.parametrize("namespace", ["literal", "main", "relationships"])
def test_open_edit_add_worksheet_to_prefixed_strict_workbook(namespace: str) -> None:
    # Arrange
    main = "http://purl.oclc.org/ooxml/spreadsheetml/main"
    rel = "http://purl.oclc.org/ooxml/officeDocument/relationships"
    source = ruxcel.Workbook.new()
    source.add_worksheet("Source").write("A1", number=1)
    output = BytesIO()
    with ZipFile(BytesIO(source.to_bytes())) as before, ZipFile(output, "w") as after:
        for name in before.namelist():
            xml = before.read(name).decode()
            xml = xml.replace("http://schemas.openxmlformats.org/spreadsheetml/2006/main", main)
            xml = xml.replace(
                "http://schemas.openxmlformats.org/officeDocument/2006/relationships", rel
            )
            if name in ("xl/workbook.xml", "xl/_rels/workbook.xml.rels", "[Content_Types].xml"):
                xml = ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode")
            if name == "xl/workbook.xml" and namespace == "main":
                xml = xml.replace(main, main.replace("main", "ma&#105;n"))
            if name == "xl/workbook.xml" and namespace == "relationships":
                assert rel in xml
                xml = xml.replace(rel, rel.replace("relationships", "relat&#x69;onships"))
            after.writestr(name, xml)
    edited = ruxcel.Workbook.open_edit_bytes(output.getvalue())

    # Act
    extra = edited.add_worksheet("Extra")
    extra.write("A1", link="https://example.com")
    extra.write_matrix(
        "B1",
        [["Amount"], [2]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    assert reopened.worksheet("Extra").cell("A1").link.url == "https://example.com"
    assert reopened.worksheet("Extra").cell("B2").number == 2
    assert reopened.worksheet("Extra").table("Sales").name == "Sales"
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        (settings,) = workbook.findall(f"{{{main}}}calcPr")
        assert settings.get("fullCalcOnLoad") == "1"
        sheet = workbook.find(f"{{{main}}}sheets/{{{main}}}sheet[@name='Extra']")
        assert sheet is not None
        identifier = sheet.attrib[f"{{{rel}}}id"]
        relationship = relationships.find(f"{{*}}Relationship[@Id='{identifier}']")
        assert relationship is not None
        assert relationship.get("Type") == f"{rel}/worksheet"
        part = normpath(join("xl", relationship.attrib["Target"])).lstrip("/")
        root = ElementTree.fromstring(archive.read(part))
        assert root.tag == f"{{{main}}}worksheet"
        assert root.find(f"{{{main}}}sheetData") is not None
        directory, _, filename = part.rpartition("/")
        references = ElementTree.fromstring(archive.read(f"{directory}/_rels/{filename}.rels"))
        by_id = {item.attrib["Id"]: item for item in references}
        link = root.find(f"{{{main}}}hyperlinks/{{{main}}}hyperlink")
        table = root.find(f"{{{main}}}tableParts/{{{main}}}tablePart")
        assert link is not None
        assert table is not None
        assert by_id[link.attrib[f"{{{rel}}}id"]].get("Type") == f"{rel}/hyperlink"
        table_rel = by_id[table.attrib[f"{{{rel}}}id"]]
        assert table_rel.get("Type") == f"{rel}/table"
        table_part = normpath(join(directory, table_rel.attrib["Target"])).lstrip("/")
        assert ElementTree.fromstring(archive.read(table_part)).tag == f"{{{main}}}table"


def test_open_edit_resolves_renamed_worksheet_part() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", text="source")
    report.write("B1", link="https://example.com")
    report.set_column_width("A", 20)
    report.set_row_height(1, 30)
    report.merge("C1:D1")
    report.write_matrix(
        "E1",
        [["Item"], ["first"]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items"),
    )
    other = source.add_worksheet("Other")
    other.write("A1", text="other")
    other.write("B1", link="https://other.example.com")
    other.set_column_width("A", 35)
    other.merge("A2:B2")
    renamed = _rename_worksheet_part(source.to_bytes())

    # Act
    workbook = ruxcel.Workbook.open_edit_bytes(renamed)
    worksheet = workbook.worksheet("Report")

    # Assert
    assert worksheet.cell("B1").link.url == "https://example.com"
    assert worksheet.column_width("A") is not None
    assert worksheet.row_height(1) == 30
    assert worksheet.table("Items").name == "Items"
    with pytest.raises(ValueError, match="non-anchor"):
        worksheet.write("D1", text="blocked")

    worksheet.write("A2", text="patched")
    result = workbook.to_bytes()
    with ZipFile(BytesIO(result)) as archive:
        assert "xl/worksheets/reports/custom.xml" in archive.namelist()
        assert "xl/worksheets/sheet1.xml" in archive.namelist()
        assert "xl/worksheets/sheet2.xml" not in archive.namelist()
    reopened = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")
    assert reopened.cell("A2").value == "patched"


@pytest.mark.parametrize(
    ("target", "part"),
    [
        ("worksheets/sheet1.xml", "xl/worksheets/sheet1.xml"),
        ("/xl/worksheets/sheet1.xml", "xl/worksheets/sheet1.xml"),
        ("./worksheets/sheet1.xml", "xl/worksheets/sheet1.xml"),
        ("../custom/sales.xml", "custom/sales.xml"),
        ("/custom/sales.xml", "custom/sales.xml"),
        ("/sales.xml", "sales.xml"),
        ("/xl/worksheets/a&b.xml", "xl/worksheets/a&b.xml"),
    ],
    ids=["relative", "absolute", "dot", "parent", "custom", "root", "escaped"],
)
def test_worksheet_relationship_targets(target: str, part: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Other").write("B2", number=91)
    sales = source.add_worksheet("Sales")
    sales.write("B2", number=24)
    sales.write("B3", link="https://example.com")
    sales.write("C2", formula="=B2*2")
    data = _rename_worksheet_part(source.to_bytes(), target=target, part=part)
    config = ruxcel.BatchConfig(start_row=2, start_column="B", end_column="B", metadata=True)

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data)
    with ruxcel.scan_batches(data, sheet="Sales", config=config) as batches:
        rows = next(batches).rows
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Sales").write("B2", number=48)
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    assert opened.worksheet("Sales").cell("B2").number == rows[0][0].number == 24
    assert restored.worksheet("Sales").cell("B2").number == 48
    assert restored.worksheet("Sales").cell("C2").formula.expression == "=B2*2"
    assert rows[1][0].link.url == "https://example.com"
    assert restored.worksheet("Sales").cell("B3").link.url == "https://example.com"
    assert restored.worksheet("Other").cell("B2").number == 91
    assert_package_relationships(output)
    with ZipFile(BytesIO(data)) as original, ZipFile(BytesIO(output)) as archive:
        assert sorted(archive.namelist()) == sorted(original.namelist())
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        changed = ElementTree.fromstring(archive.read(part))
        other = ElementTree.fromstring(archive.read("xl/worksheets/reports/custom.xml"))
    id_attribute = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    targets = {item.attrib["Id"]: item.attrib["Target"] for item in relationships}
    assert [
        (sheet.attrib["name"], sheet.attrib["sheetId"], sheet.attrib[id_attribute])
        for sheet in workbook.findall("{*}sheets/{*}sheet")
    ] == [("Other", "1", "rId1"), ("Sales", "2", "rId2")]
    assert targets["rId1"] == "worksheets/reports/custom.xml"
    assert targets["rId2"] == target
    assert changed.findtext(".//{*}c[@r='B2']/{*}v") == "48"
    assert other.findtext(".//{*}c[@r='B2']/{*}v") == "91"


_NAMESPACE_REWRITES: list[tuple[str, Callable[[str], str]]] = [
    (
        "xl/workbook.xml",
        lambda xml: xml.replace(" xmlns:r=", " xmlns:ref=").replace(" r:id=", " ref:id="),
    ),
    (
        "xl/workbook.xml",
        lambda xml: ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode"),
    ),
    (
        "xl/workbook.xml",
        lambda xml: xml.replace(
            "<sheets>",
            '<sheets xmlns:other="urn:other"><other:sheet name="Sales" r:id="rId2"/>',
        ),
    ),
    ("xl/workbook.xml", lambda xml: xml.replace('r:id="rId1"', 'r:id="rId&#49;"')),
    ("xl/workbook.xml", lambda xml: xml.replace('sheetId="1"', 'sheetId=" 1 "')),
    (
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace("worksheets/sheet1.xml", "/xl/worksheets/sheet&#49;.xml"),
    ),
    ("xl/_rels/workbook.xml.rels", lambda xml: xml.replace('Id="rId1"', 'Id="rId&#49;"')),
    (
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace(
            "</Relationships>",
            '<o:Relationship xmlns:o="urn:other" Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet2.xml"/></Relationships>',
        ),
    ),
    (
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace(
            "</Relationships>",
            '<o:ext xmlns:o="urn:other"><o:Relationship Id="rId1" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
            'Target="worksheets/sheet2.xml"/></o:ext></Relationships>',
        ),
    ),
]


@pytest.mark.parametrize(
    ("part", "rewrite"),
    _NAMESPACE_REWRITES,
    ids=[
        "relationship-prefix",
        "all-prefixes",
        "foreign-sheet",
        "escaped-sheet-id",
        "padded-sheet-id",
        "escaped-target",
        "escaped-relationship-id",
        "foreign-relationship",
        "nested-relationship",
    ],
)
def test_worksheet_identity_uses_workbook_namespaces(
    part: str, rewrite: Callable[[str], str]
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Sales").write("A1", number=24)
    source.add_worksheet("Other").write("A1", number=91)
    data = replace_zip_part(source.to_bytes(), part, rewrite)
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data)
    with ruxcel.scan_batches(data, sheet="Sales", config=config) as batches:
        streamed = next(batches).rows[0][0].number
    edited = ruxcel.Workbook.open_edit_bytes(data)
    original = edited.worksheet("Sales").cell("A1").number
    edited.worksheet("Sales").write("A1", number=48)
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    assert opened.worksheet("Sales").cell("A1").number == streamed == original == 24
    assert restored.worksheet("Sales").cell("A1").number == 48
    assert restored.worksheet("Other").cell("A1").number == 91
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        sales = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        other = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
    assert sales.findtext(".//{*}c[@r='A1']/{*}v") == "48"
    assert other.findtext(".//{*}c[@r='A1']/{*}v") == "91"


def _assert_report_relationships(data: bytes, url: str) -> None:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        sheets = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        report = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        references = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    key = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    (sheet,) = workbook.findall("{*}sheets/{*}sheet")
    (link,) = report.findall("{*}hyperlinks/{*}hyperlink")
    (table,) = report.findall("{*}tableParts/{*}tablePart")
    targets = {item.attrib["Id"]: item.attrib["Target"] for item in sheets}
    by_id = {item.attrib["Id"]: item for item in references}
    assert sheet.get("name") == "Report"
    assert targets[sheet.attrib[key]] == "worksheets/sheet1.xml"
    assert link.get("ref") == "A2"
    assert by_id[link.attrib[key]].get("Target") == url
    assert by_id[link.attrib[key]].get("TargetMode") == "External"
    assert by_id[table.attrib[key]].get("Target") == "../tables/table1.xml"


@pytest.mark.parametrize("part", ["xl/workbook.xml", "xl/worksheets/sheet1.xml"])
@pytest.mark.parametrize("reference", ["i", "&#105;", "&#x69;"], ids=["literal", "decimal", "hex"])
def test_relationship_namespace_preserves_link_and_table(part: str, reference: str) -> None:
    # Arrange
    url = "https://example.com/doc"
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A2", link=ruxcel.Link(url, "Document"))
    report.write_matrix(
        "G1", [["Item"], ["first"]], table=ruxcel.TableSpec(header_first_row=True, name="Items")
    )
    suffix = f"/relat{reference}onships"
    data = replace_zip_part(
        source.to_bytes(), part, lambda xml: xml.replace("/relationships", suffix)
    )
    plain = ruxcel.BatchConfig(start_row=2, end_column="A", metadata=False)
    linked = ruxcel.BatchConfig(start_row=2, end_column="A", metadata=True)

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data)
    rendered = ruxcel.Workbook.open_template_bytes(data).render({})
    with ruxcel.scan_batches(data, sheet="Report", config=plain) as batches:
        text = next(batches).rows[0][0]
    with ruxcel.scan_batches(data, sheet="Report", config=linked) as batches:
        streamed = next(batches).rows[0][0]
    edited = ruxcel.Workbook.open_edit_bytes(data)
    original_type = edited.worksheet("Report").cell("A2").type
    unchanged = edited.to_bytes()
    edited.worksheet("Report").write("B2", number=3)
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    assert text.type is ruxcel.CellType.TEXT
    assert text.value == "Document"
    assert original_type is ruxcel.CellType.LINK
    cells: list[ruxcel.BatchCell | ruxcel.Cell] = [streamed]
    for book in (opened, rendered, edited, reopened):
        sheet = book.worksheet("Report")
        cells.append(sheet.cell("A2"))
        assert sheet.table("Items").name == "Items"
    for cell in cells:
        assert cell.type is ruxcel.CellType.LINK
        assert cell.value == cell.link.url == url
        assert cell.link.display_text == "Document"
    assert reopened.worksheet("Report").cell("B2").number == 3
    with ZipFile(BytesIO(data)) as original, ZipFile(BytesIO(unchanged)) as archive:
        assert suffix.encode() in original.read(part)
        assert archive.read(part) == original.read(part)
    for output in (unchanged, saved, rendered.to_bytes()):
        _assert_report_relationships(output, url)


@pytest.mark.parametrize(
    ("part", "before", "after", "error"),
    [
        ("xl/workbook.xml", 'name="Other"', 'name="Sales"', "duplicate worksheet name"),
        ("xl/workbook.xml", 'name="Other"', 'name="sales"', "duplicate worksheet name"),
        ("xl/workbook.xml", 'sheetId="2"', 'sheetId="1"', "duplicate sheetId"),
        ("xl/workbook.xml", 'sheetId="2"', 'sheetId=" 01 "', "duplicate sheetId"),
        (
            "xl/workbook.xml",
            "/relationships",
            "/relat&#106;onships",
            "missing worksheet relationship",
        ),
        (
            "xl/_rels/workbook.xml.rels",
            "</Relationships>",
            (
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                'relationships/worksheet" Target="worksheets/sheet2.xml"/></Relationships>'
            ),
            "duplicate relationship Id",
        ),
        (
            "xl/_rels/workbook.xml.rels",
            "/relationships/worksheet",
            "/relationships/styles",
            "invalid worksheet relationship",
        ),
        (
            "xl/_rels/workbook.xml.rels",
            "worksheets/sheet1.xml",
            "/xl/worksheets/sheet1.xml/",
            "invalid worksheet target",
        ),
        (
            "xl/_rels/workbook.xml.rels",
            "worksheets/sheet1.xml",
            "/xl/styles.xml",
            "invalid worksheet part",
        ),
        (
            "xl/_rels/workbook.xml.rels",
            "worksheets/sheet1.xml",
            "/xl/worksheets/sheet2.xml",
            "duplicate worksheet part",
        ),
    ],
    ids=[
        "name",
        "case",
        "sheet-id",
        "numeric-sheet-id",
        "foreign-relationship-namespace",
        "relationship-id",
        "type",
        "directory",
        "styles",
        "part",
    ],
)
def test_worksheet_relationship_rejects_wrong_part(
    part: str, before: str, after: str, error: str
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Sales").write("A1", number=24)
    source.add_worksheet("Other").write("A1", number=91)
    data = replace_zip_part(source.to_bytes(), part, lambda xml: xml.replace(before, after))
    config = ruxcel.BatchConfig(end_column="A")

    # Act / Assert
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_edit_bytes(data)
    with (
        pytest.raises(ValueError, match=error),
        ruxcel.scan_batches(data, sheet="Sales", config=config) as batches,
    ):
        next(batches)


@pytest.mark.parametrize(
    "target",
    [
        "/xl//worksheets/sheet1.xml",
        "worksheets//sheet1.xml",
        "//xl/worksheets/sheet1.xml",
        "/../xl/worksheets/sheet1.xml",
        "../../xl/worksheets/sheet1.xml",
        "worksheets/../../../xl/worksheets/sheet1.xml",
    ],
)
def test_worksheet_relationship_rejects_invalid_path(target: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Sales").write("A1", number=24)
    data = replace_zip_part(
        source.to_bytes(),
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace("worksheets/sheet1.xml", target),
    )
    config = ruxcel.BatchConfig(end_column="A")

    # Act / Assert
    with pytest.raises(OSError, match="invalid worksheet target"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match="invalid worksheet target"):
        ruxcel.Workbook.open_edit_bytes(data)
    with (
        pytest.raises(ValueError, match="invalid worksheet target"),
        ruxcel.scan_batches(data, sheet="Sales", config=config) as batches,
    ):
        next(batches)


_INVALID_ROOTS: list[Callable[[str], str]] = [
    lambda xml: xml.replace(
        'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"', 'xmlns="urn:other"'
    ),
    lambda xml: "",
]


@pytest.mark.parametrize(
    "rewrite",
    _INVALID_ROOTS,
    ids=["foreign-namespace", "empty-part"],
)
def test_worksheet_readers_reject_missing_root(rewrite: Callable[[str], str]) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Sales").write("A1", number=24)
    data = replace_sheet_xml(source.to_bytes(), rewrite)
    config = ruxcel.BatchConfig(end_column="A")

    # Act / Assert
    with pytest.raises(OSError, match="invalid worksheet part"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match="invalid worksheet part"):
        ruxcel.Workbook.open_edit_bytes(data)
    with (
        pytest.raises(ValueError, match="invalid worksheet part"),
        ruxcel.scan_batches(data, sheet="Sales", config=config) as batches,
    ):
        list(batches)


@pytest.mark.parametrize("operation", ["add", "delete", "clear"])
def test_root_worksheet_resolves_table_relationships(operation: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Other")
    sales = source.add_worksheet("Sales")
    sales.write_matrix(
        "A1", [["Item"], ["first"]], table=ruxcel.TableSpec(header_first_row=True, name="Items")
    )
    data = replace_zip_part(
        _rename_worksheet_part(source.to_bytes(), target="/sales.xml", part="sales.xml"),
        "_rels/sales.xml.rels",
        lambda xml: xml.replace('Target="../tables/', 'Target="xl/tables/'),
    )

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(data)
    worksheet = edited.worksheet("Sales")
    if operation == "add":
        worksheet.write_matrix(
            "C1", [["Cost"], [24]], table=ruxcel.TableSpec(header_first_row=True, name="Costs")
        )
    elif operation == "delete":
        worksheet.table("Items").delete()
    else:
        worksheet.clear()
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Sales")

    # Assert
    assert_package_relationships(output)
    if operation == "add":
        assert restored.table("Items").name == "Items"
        assert restored.table("Costs").name == "Costs"
    else:
        with ZipFile(BytesIO(output)) as archive:
            assert "xl/tables/table1.xml" not in archive.namelist()


def test_open_edit_patches_reordered_cell_attributes_and_preserves_text_spaces() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", text="before")
    reordered = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace('<c r="A1" t="inlineStr">', '<c t="inlineStr" r="A1">'),
    )

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(reordered)
    edited.worksheet("Report").write("A1", text=" leading and trailing ")
    result = edited.to_bytes()

    # Assert
    assert ruxcel.Workbook.open_read_bytes(result).worksheet("Report").cell("A1").value == (
        " leading and trailing "
    )
    with ZipFile(BytesIO(result)) as archive:
        assert b'<t xml:space="preserve"> leading and trailing </t>' in archive.read(
            "xl/worksheets/sheet1.xml"
        )


@pytest.mark.parametrize(
    ("address", "expected"),
    [("B1", "B1:B2"), ("A2", "A2:B2"), ("B3", "B2:B3"), ("C2", "B2:C2"), ("E8", "B2:E8")],
)
def test_open_edit_expands_sheet_dimension(address: str, expected: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Input").write("B2", text="start")
    workbook = ruxcel.Workbook.open_edit_bytes(source.to_bytes())

    # Act
    workbook.worksheet("Input").write(address, text="finish")
    output = workbook.to_bytes()

    # Assert
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert restored.cell("B2").value == "start"
    assert restored.cell(address).value == "finish"
    with ZipFile(BytesIO(output)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert sheet.find(f"{{*}}dimension[@ref='{expected}']") is not None


@pytest.mark.parametrize(
    ("operation", "expected"), [("cell", "B2"), ("sheet", "A1"), ("style", "B2:F9")]
)
def test_open_edit_sheet_dimension_after_clear_or_style(operation: str, expected: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Input")
    report.write("B2", text="start")
    report.write("E8", text="finish")
    workbook = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    sheet = workbook.worksheet("Input")

    # Act
    if operation == "cell":
        sheet.cell("E8").clear()
    elif operation == "sheet":
        sheet.clear()
    else:
        sheet.cell("F9").set_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    output = workbook.to_bytes()

    # Assert
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    if operation == "style":
        assert _cell_font(restored.cell("F9")).bold is True
    else:
        assert restored.cell("E8").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(output)) as archive:
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert root.find(f"{{*}}dimension[@ref='{expected}']") is not None


@pytest.mark.parametrize(("count", "expected"), [(0, "A1"), (1, "B2"), (4, "B2:B5")])
def test_template_repeating_rows_update_sheet_dimension(count: int, expected: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Input")
    sheet.write_column("B2", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    template = ruxcel.Workbook.open_template_bytes(source.to_bytes())

    # Act
    result = template.render({"items": [{"name": "Ada"}] * count}).to_bytes()

    # Assert
    restored = ruxcel.Workbook.open_read_bytes(result).worksheet("Input")
    assert [restored.cell(f"B{n}").value for n in range(2, 2 + count)] == ["Ada"] * count
    assert restored.cell(f"B{2 + count}").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(result)) as archive:
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert root.find(f"{{*}}dimension[@ref='{expected}']") is not None


def _implicit_styled_blank() -> bytes:
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Input")
    sheet.write("B2", text="start")
    sheet.cell("C2").set_style(ruxcel.Style(number_format="0.00"))
    return replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace('<c r="C2" ', "<c "))


def _checked_sheet_xml(data: bytes) -> bytes:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        return archive.read("xl/worksheets/sheet1.xml")


def test_read_implicit_styled_blank() -> None:
    # Arrange
    data = _implicit_styled_blank()

    # Act
    read = ruxcel.Workbook.open_read_bytes(data)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    unchanged = edited.to_bytes()

    # Assert
    for book in read, edited:
        sheet = book.worksheet("Input")
        assert sheet.cell("B2").value == "start"
        assert sheet.cell("C2").type is ruxcel.CellType.EMPTY
        assert sheet.cell("C2").style.number_format == "0.00"
    assert _checked_sheet_xml(unchanged) == _checked_sheet_xml(data)


@pytest.mark.parametrize(
    ("operation", "addresses", "dimension", "number_format"),
    [
        ("clear_before", ["C2"], "C2", "0.00"),
        ("clear", ["B2"], "B2", "General"),
        ("write", ["B2", "C2"], "B2:C2", "0.00"),
        ("style", ["B2", "C2"], "B2:C2", "0%"),
    ],
)
def test_edit_implicit_styled_blank(
    operation: str, addresses: list[str], dimension: str, number_format: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_implicit_styled_blank())
    sheet = workbook.worksheet("Input")

    # Act
    if operation == "clear_before":
        sheet.cell("B2").clear()
    elif operation == "clear":
        sheet.cell("C2").clear()
    elif operation == "write":
        sheet.write("C2", number=6)
    else:
        sheet.cell("C2").set_style(ruxcel.Style(number_format="0%"))
    current_format = sheet.cell("C2").style.number_format
    workbook.commit()
    outputs = workbook.to_bytes(), workbook.to_bytes()

    # Assert
    assert current_format == sheet.cell("C2").style.number_format == number_format
    for data in outputs:
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Input")
        assert restored.cell("B2").value == ("" if operation == "clear_before" else "start")
        assert restored.cell("C2").style.number_format == number_format
        if operation == "write":
            assert restored.cell("C2").number == 6
        else:
            assert restored.cell("C2").type is ruxcel.CellType.EMPTY
        root = ElementTree.fromstring(_checked_sheet_xml(data))
        assert [c.get("r") for c in root.findall("{*}sheetData/{*}row/{*}c")] == addresses
        assert root.find(f"{{*}}dimension[@ref='{dimension}']") is not None


def test_write_implicit_styled_blank_preserves_extension_attributes() -> None:
    # Arrange
    attributes = """xmlns:x="urn:other" x:r="kept" x:note='kept &amp; "checked"'"""
    data = replace_sheet_xml(
        _implicit_styled_blank(), lambda xml: xml.replace("<c s=", f"<c {attributes} s=")
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Input").write("C2", number=6)
    output = workbook.to_bytes()

    # Assert
    root = ElementTree.fromstring(_checked_sheet_xml(output))
    (cell,) = root.findall("{*}sheetData/{*}row/{*}c[@r='C2']")
    assert cell.get("{urn:other}r") == "kept"
    assert cell.get("{urn:other}note") == 'kept & "checked"'
    assert cell.findtext("{*}v") == "6"
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert _number_and_format(restored.cell("C2")) == (6, "0.00")


def _template_with_styled_blank(*, implicit: bool) -> bytes:
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Input")
    sheet.write_column("B2", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    sheet.cell("C3").set_style(ruxcel.Style(number_format="0.00"))
    address = "" if implicit else 'r="C3" '
    return replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace('<c r="C3" ', f'<c {address}xmlns:x="urn:other" x:note="kept" '),
    )


@pytest.mark.parametrize("compile_book", [False, True], ids=["open-template", "compile"])
@pytest.mark.parametrize("count", [0, 1, 3])
def test_template_repeats_implicit_styled_blank(compile_book: bool, count: int) -> None:
    # Arrange
    data = _template_with_styled_blank(implicit=True)
    template = (
        ruxcel.Template.compile(ruxcel.Workbook.open_edit_bytes(data))
        if compile_book
        else ruxcel.Workbook.open_template_bytes(data)
    )

    # Act
    result = template.render({"items": [{"name": "Ada"}] * count})
    output = result.to_bytes()

    # Assert
    for book in result, ruxcel.Workbook.open_read_bytes(output):
        rendered = book.worksheet("Input")
        for row in range(2, 2 + count):
            assert rendered.cell(f"B{row}").value == "Ada"
            assert rendered.cell(f"C{row}").style.number_format == "0.00"
        assert rendered.cell(f"C{2 + count}").style.number_format == "General"
    root = ElementTree.fromstring(_checked_sheet_xml(output))
    cells = root.findall("{*}sheetData/{*}row/{*}c")
    assert [c.get("r") for c in cells] == [f"{col}{r}" for r in range(2, 2 + count) for col in "BC"]
    assert [c.get("{urn:other}note") for c in cells[1::2]] == ["kept"] * count
    dimension = f"B2:C{count + 1}" if count else "A1"
    assert root.find(f"{{*}}dimension[@ref='{dimension}']") is not None


@pytest.mark.parametrize("implicit", [True, False], ids=["implicit", "explicit"])
@pytest.mark.parametrize("before_compile", [True, False], ids=["before-compile", "after-render"])
def test_template_write_preserves_styled_blank_attributes(
    implicit: bool, before_compile: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_template_with_styled_blank(implicit=implicit))
    context = {"items": [{"name": "Ada"}] * 3}

    # Act
    if before_compile:
        workbook.worksheet("Input").write("C3", number=6)
    template = ruxcel.Template.compile(workbook)
    rendered = template.render(context)
    if not before_compile:
        rendered.worksheet("Input").write("C2", number=6)
    output = rendered.to_bytes()

    # Assert
    root = ElementTree.fromstring(_checked_sheet_xml(output))
    cells = root.findall("{*}sheetData/{*}row/{*}c")
    assert [c.get("r") for c in cells] == ["B2", "C2", "B3", "C3", "B4", "C4"]
    assert [c.get("{urn:other}note") for c in cells[1::2]] == ["kept"] * 3
    expected = ["6", "6", "6"] if before_compile else ["6", None, None]
    assert [c.findtext("{*}v") for c in cells[1::2]] == expected
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert _number_and_format(restored.cell("C2")) == (6, "0.00")


def test_template_clear_removes_only_the_edited_styled_blank_copy() -> None:
    # Arrange
    template = ruxcel.Workbook.open_template_bytes(_template_with_styled_blank(implicit=True))
    context = {"items": [{"name": "Ada"}, {"name": "Lin"}]}
    rendered = template.render(context)
    sheet = rendered.worksheet("Input")

    # Act
    sheet.write_matrix("C2", [[4], [9]])
    sheet.cell("C2").clear()
    edited = ruxcel.Template.compile(rendered).render({}).to_bytes()
    fresh = template.render(context).to_bytes()

    # Assert
    root = ElementTree.fromstring(_checked_sheet_xml(edited))
    cells = root.findall("{*}sheetData/{*}row/{*}c")
    assert [c.get("r") for c in cells] == ["B2", "B3", "C3"]
    assert cells[-1].get("{urn:other}note") == "kept"
    restored = ruxcel.Workbook.open_read_bytes(edited).worksheet("Input")
    assert restored.cell("C2").style.number_format == "General"
    assert _number_and_format(restored.cell("C3")) == (9, "0.00")
    original = ElementTree.fromstring(_checked_sheet_xml(fresh))
    blanks = original.findall(".//{*}c[@{urn:other}note='kept']")
    assert [c.get("r") for c in blanks] == ["C2", "C3"]
    assert all(c.find("{*}v") is None for c in blanks)


def test_template_sort_does_not_restore_replaced_xml_value() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Input")
    sheet.write_matrix(
        "A1",
        [["Rank", "Note"], [2, 99], [1, None]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items"),
    )
    sheet.write_column("A5", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace('<c r="B2"><v>99</v></c>', '<c r="B2" t="d"><v>2026-12-17</v></c>'),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    edited = workbook.worksheet("Input")
    table = edited.table("Items")
    spec = table.spec
    spec.sort_by = [ruxcel.SortKey("Rank")]

    # Act
    edited.write_matrix("B2", [[6]])
    workbook.commit()
    table.apply_spec(spec)
    rendered = ruxcel.Template.compile(workbook).render({"items": [{"name": "Ada"}]})
    output = rendered.to_bytes()

    # Assert
    root = ElementTree.fromstring(_checked_sheet_xml(output))
    assert root.find(".//{*}c[@r='B2']/{*}v") is None
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert restored.cell("B2").type is ruxcel.CellType.EMPTY
    assert restored.cell("B3").number == 6
    assert restored.cell("A5").value == "Ada"


def test_insert_rows_then_edit_implicit_styled_blanks() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Input")
    sheet.write("B2", text="start")
    sheet.write("E2", text="end")
    for column, code in zip("ACDF", ("0.0", "0.00", "0.000", "0.0000"), strict=True):
        sheet.cell(f"{column}2").set_style(ruxcel.Style(number_format=code))
    foreign = '<x:c xmlns:x="urn:other" s="1"/>'
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: (
            xml.replace('<c r="A2" ', "<c ")
            .replace('<c r="C2" ', f'{foreign}<m:c xmlns:m="{main}" ')
            .replace('<c r="D2" ', "<c ")
            .replace('<c r="F2" ', "<c ")
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    edited = workbook.worksheet("Input")

    # Act
    edited.insert_rows(2)
    edited.cell("B3").clear()
    edited.write("D3", number=4)
    edited.cell("F3").set_style(ruxcel.Style(number_format="0%"))
    output = workbook.to_bytes()

    # Assert
    for current in edited, ruxcel.Workbook.open_read_bytes(output).worksheet("Input"):
        assert current.cell("A3").style.number_format == "0.0"
        assert current.cell("B3").type is ruxcel.CellType.EMPTY
        assert current.cell("C3").style.number_format == "0.00"
        assert _number_and_format(current.cell("D3")) == (4, "0.000")
        assert current.cell("E3").value == "end"
        assert current.cell("F3").style.number_format == "0%"
    xml = _checked_sheet_xml(output).decode()
    assert foreign in xml
    root = ElementTree.fromstring(xml)
    cells = root.findall(f"{{*}}sheetData/{{*}}row/{{{main}}}c")
    assert [c.get("r") for c in cells] == ["A3", "C3", "D3", "E3", "F3"]
    assert root.find("{*}dimension[@ref='A3:F3']") is not None


def test_implicit_styled_blank_at_worksheet_limit() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Input")
    sheet.write("XFC1048575", text="start")
    sheet.write("XFC1048576", text="end")
    sheet.cell("XFD1048576").set_style(ruxcel.Style(number_format="0.00"))
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('<c r="XFD1048576" ', "<c ")
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    edited = workbook.worksheet("Input")
    edited.cell("XFC1048576").clear()
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"worksheet bounds.*Input!1"):
        edited.insert_rows(1)

    # Assert
    unchanged = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(unchanged).worksheet("Input")
    assert restored.cell("XFD1048576").style.number_format == "0.00"
    root = ElementTree.fromstring(_checked_sheet_xml(unchanged))
    cells = root.findall("{*}sheetData/{*}row/{*}c")
    assert [c.get("r") for c in cells] == ["XFC1048575", "XFD1048576"]
    assert root.find("{*}dimension[@ref='XFC1048575:XFD1048576']") is not None

    # Act
    edited.cell("XFD1048576").clear()
    workbook.commit()
    edited.insert_rows(1)
    output = workbook.to_bytes()

    # Assert
    moved = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert moved.cell("XFC1048576").value == "start"
    root = ElementTree.fromstring(_checked_sheet_xml(output))
    assert [c.get("r") for c in root.findall("{*}sheetData/{*}row/{*}c")] == ["XFC1048576"]
    assert root.find("{*}dimension[@ref='XFC1048576']") is not None


@pytest.mark.parametrize(
    ("rows", "error"),
    [
        pytest.param(
            '<row r="1"><c r="A1"><v>7</v></c></row><row r="1048577"><c s="2"/></row>',
            "worksheet bounds",
            id="invalid-row",
        ),
        pytest.param('<row r="4294967297"><c s="2"/></row>', "worksheet bounds", id="row-overflow"),
        pytest.param(
            '<row r="1048576"><c r="A1048576"><v>7</v></c></row><row><c s="2"/></row>',
            "worksheet bounds",
            id="implicit-row",
        ),
        pytest.param(
            '<row r="1"><c r="XFD1"><v>7</v></c><c s="2"/></row>',
            "worksheet bounds",
            id="implicit-column",
        ),
        pytest.param(
            '<row r="1"><c r="A4294967297"><v>7</v></c><c s="2"/></row>',
            "invalid address: A4294967297",
            id="cell-row-overflow",
        ),
        pytest.param(
            '<row r="1"><c r="ZZZZZZZZ1"><v>7</v></c><c s="2"/></row>',
            "invalid address: ZZZZZZZZ1",
            id="cell-column-overflow",
        ),
        pytest.param(
            '<row r="1"><c r="XFE1"/><c s="2"/></row>',
            "invalid address: XFE1",
            id="invalid-blank-neighbour",
        ),
    ],
)
def test_reject_implicit_styled_blank_outside_worksheet(rows: str, error: str) -> None:
    # Arrange
    def replace_rows(xml: str) -> str:
        start = xml.index("<sheetData>") + len("<sheetData>")
        return xml[:start] + rows + xml[xml.index("</sheetData>") :]

    data = replace_sheet_xml(_implicit_styled_blank(), replace_rows)

    # Act / Assert
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_template_bytes(data)


@pytest.mark.parametrize("content", ["<v>6</v>", "<f>1+2</f>"], ids=["value", "formula"])
def test_reject_cell_content_without_address(content: str) -> None:
    # Arrange
    data = replace_sheet_xml(
        _implicit_styled_blank(), lambda xml: xml.replace("</row>", f"<c>{content}</c></row>")
    )

    # Act / Assert
    with pytest.raises(OSError, match="cell has no reference"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match="cell has no reference"):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match="cell has no reference"):
        ruxcel.Workbook.open_template_bytes(data)


def test_open_edit_sheet_dimension_includes_implicit_styled_blank() -> None:
    # Arrange
    data = _implicit_styled_blank()
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Input").write("B3", text="finish")
    output = workbook.to_bytes()

    # Assert
    with ZipFile(BytesIO(output)) as archive:
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    first, blank = root.findall("{*}sheetData/{*}row[@r='2']/{*}c")
    assert first.get("r") == "B2"
    assert blank.get("r") is None
    assert blank.get("s") is not None
    assert root.find("{*}dimension[@ref='B2:C3']") is not None


@pytest.mark.parametrize("present", [True, False], ids=["prefixed", "absent"])
def test_open_edit_sheet_dimension_preserves_extensions(present: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Input").write("B2", text="start")
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    other = '<x:dimension xmlns:x="urn:other" ref="J5"/>'
    prefix = f'<s:dimension xmlns:s="{main}" xmlns:x="urn:other" x:ref="kept"'
    dimension = f'{prefix} ref="B2"></s:dimension>' if present else ""
    extension = (
        '<extLst><ext uri="urn:other"><dimension ref="K8"/>'
        '<row r="9"><c r="X9"/></row></ext></extLst>'
    )
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace('<dimension ref="B2"/>', other + dimension).replace(
            "</worksheet>", extension + "</worksheet>"
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Input").write("E8", text="finish")
    output = workbook.to_bytes()

    # Assert
    assert ruxcel.Workbook.open_read_bytes(output).worksheet("Input").cell("E8").value == "finish"
    with ZipFile(BytesIO(output)) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml").decode()
    root = ElementTree.fromstring(xml)
    assert other in xml
    assert extension in xml
    dimensions = root.findall(f"{{{main}}}dimension")
    if present:
        assert dimensions == [root[1]]
        assert dimensions[0].attrib == {"{urn:other}ref": "kept", "ref": "B2:E8"}
        assert "<s:dimension " in xml
    else:
        assert not dimensions


@pytest.mark.parametrize("local", ["cell", "dimension", "extension"])
def test_open_edit_sheet_dimension_after_local_namespace(local: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Input").write("E8", text="start")
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    local_ns = f'xmlns:s="{main}" xmlns=""'

    def declare_locally(xml: str) -> str:
        if local == "cell":
            return xml.replace(
                '<c r="E8" t="s"><v>0</v></c>',
                f'<s:c {local_ns} r="E8" t="s"><s:v>0</s:v></s:c>',
            )
        if local == "dimension":
            return xml.replace(
                '<dimension ref="E8"/>', f'<s:dimension {local_ns} ref="E8"></s:dimension>'
            )
        return xml.replace("</row>", '<extra xmlns="urn:other"><c r="K8"/></extra></row>')

    data = replace_sheet_xml(source.to_bytes(), declare_locally)
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Input").write("G8", text="finish")
    output = workbook.to_bytes()

    # Assert
    with ZipFile(BytesIO(output)) as archive:
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert root.find(f"{{{main}}}dimension[@ref='E8:G8']") is not None
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert restored.cell("E8").value == "start"
    assert restored.cell("G8").value == "finish"


@pytest.mark.parametrize("foreign", ["strict", "unqualified", "transitional"])
@pytest.mark.parametrize(
    ("operation", "dimension", "start", "expected"),
    [
        ("write", "E8:G8", 8, "finish"),
        ("style", "E8:G8", 8, ""),
        ("clear", "E8", 8, ""),
        ("shift", "E9:G9", 9, "existing"),
    ],
)
def test_open_edit_sheet_dimension_ignores_foreign_rows_and_cells(
    operation: str, dimension: str, start: int, expected: str, foreign: str
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Input")
    report.write("E8", text="start")
    if operation in ("clear", "shift"):
        report.write("G8", text="existing")

    transitional = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    strict = "http://purl.oclc.org/ooxml/spreadsheetml/main"
    main, other = (strict, transitional) if foreign == "transitional" else (transitional, strict)
    if foreign == "unqualified":
        declarations = ""
        prefix, local = "", ' xmlns=""'
    else:
        declarations = (
            f'xmlns:x="{other}" '
            'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" '
            'mc:Ignorable="x" '
        )
        prefix, local = "x:", ""
    row = f'<{prefix}row{local} r="8"/>'
    cell = f'<{prefix}c{local} r="G8"/>'
    if operation != "write":
        cell = f'<{prefix}c{local} r="G8" s="99"><{prefix}v>99</{prefix}v></{prefix}c>'

    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: (
            xml.replace(transitional, main)
            .replace("<worksheet ", f"<worksheet {declarations}")
            .replace('<row r="8"', row + '<row r="8"')
            .replace('<c r="E8"', cell + '<c r="E8"')
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Input")
    config = ruxcel.BatchConfig(start_row=start, start_column="E", end_column="G")

    # Act
    if operation == "write":
        sheet.write("G8", text="finish")
    elif operation == "style":
        sheet.cell("G8").set_style(ruxcel.Style(number_format="0.00"))
    elif operation == "clear":
        sheet.cell("G8").clear()
    else:
        sheet.insert_rows(8)
    output = workbook.to_bytes()
    with ruxcel.scan_batches(output, sheet="Input", config=config) as batches:
        rows = [[entry.value for entry in values] for batch in batches for values in batch.rows]

    # Assert
    with ZipFile(BytesIO(output)) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml").decode()
    assert row in xml
    assert cell in xml
    root = ElementTree.fromstring(xml)
    assert root.find(f"{{{main}}}dimension[@ref='{dimension}']") is not None
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert restored.cell(f"E{start}").value == "start"
    assert restored.cell(f"G{start}").value == expected
    assert rows == [["start", "", expected]]
    if operation in ("style", "clear"):
        assert restored.cell("G8").type is ruxcel.CellType.EMPTY
    if operation == "style":
        assert restored.cell("G8").style.number_format == "0.00"


@pytest.mark.parametrize(
    "namespace",
    ["http://purl.oclc.org/ooxml/spreadsheetml/main", ""],
    ids=["strict", "unqualified"],
)
def test_open_edit_clear_preserves_foreign_sheet_data(namespace: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Input").write("E8", text="start")
    foreign = f'<sheetData xmlns="{namespace}"><row r="9"><c r="X9"><v>99</v></c></row></sheetData>'
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace("<sheetData>", foreign + "<sheetData>")
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Input").clear()
    output = workbook.to_bytes()

    # Assert
    with ZipFile(BytesIO(output)) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml").decode()
    assert foreign in xml
    root = ElementTree.fromstring(xml)
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    assert root.find(f"{main}dimension[@ref='A1']") is not None
    (cleared,) = root.findall(f"{main}sheetData")
    assert len(cleared) == 0
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert restored.cell("E8").type is ruxcel.CellType.EMPTY
    assert restored.cell("X9").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize(
    "namespace",
    ["http://purl.oclc.org/ooxml/spreadsheetml/main", "urn:other"],
    ids=["strict", "vendor"],
)
def test_open_edit_write_ignores_foreign_array_formula(namespace: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Input").write("E8", text="start")
    foreign = (
        f'<x:c xmlns:x="{namespace}" r="G8"><x:f t="array" ref="G8:H8">1+2</x:f><x:v>3</x:v></x:c>'
    )
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('<c r="E8"', foreign + '<c r="E8"')
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    workbook.worksheet("Input").write("G8", text="finish")
    output = workbook.to_bytes()

    # Assert
    with ZipFile(BytesIO(output)) as archive:
        xml = archive.read("xl/worksheets/sheet1.xml").decode()
    assert foreign in xml
    assert ElementTree.fromstring(xml).find("{*}dimension[@ref='E8:G8']") is not None
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Input")
    assert restored.cell("E8").value == "start"
    assert restored.cell("G8").value == "finish"
    assert restored.cell("H8").type is ruxcel.CellType.EMPTY


def test_open_edit_keeps_untouched_sheet_dimension() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Keep").write("B2", text="start")
    source.add_worksheet("Input")
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace('ref="B2"', 'ref="A1:J42"'))
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    unchanged = workbook.to_bytes()
    workbook.worksheet("Input").write("E8", text="finish")
    edited = workbook.to_bytes()

    # Assert
    for output in unchanged, edited:
        with ZipFile(BytesIO(output)) as archive:
            root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert root.find("{*}dimension[@ref='A1:J42']") is not None


def replace_sheet_xml(data: bytes, replace: Callable[[str], str]) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as result:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                content = replace(content.decode()).encode()
            result.writestr(item, content)
    return output.getvalue()


def replace_zip_part(data: bytes, part: str, replace: Callable[[str], str]) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as result:
        for item in source.infolist():
            content = source.read(item)
            if item.filename == part:
                content = replace(content.decode()).encode()
            result.writestr(item, content)
    return output.getvalue()


def _with_date_1904(data: bytes) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as result:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename == "xl/workbook.xml":
                content = content.replace(b"<workbookPr ", b'<workbookPr date1904="1" ')
            elif item.filename == "xl/worksheets/sheet1.xml":
                content = content.replace(b"<v>1463</v>", b"<v>1</v>").replace(
                    b"<v>1463.5</v>", b"<v>1.5</v>"
                )
            result.writestr(item, content)
    return output.getvalue()


def _rename_worksheet_part(
    data: bytes,
    *,
    target: str = "worksheets/sheet1.xml",
    part: str = "xl/worksheets/sheet1.xml",
) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as result:
        for item in source.infolist():
            name = item.filename
            content = source.read(name)
            if name == "xl/worksheets/sheet1.xml":
                name = "xl/worksheets/reports/custom.xml"
            elif name == "xl/worksheets/sheet2.xml":
                name = part
            elif name == "xl/worksheets/_rels/sheet1.xml.rels":
                name = "xl/worksheets/reports/_rels/custom.xml.rels"
                content = content.replace(b'Target="../tables/', b'Target="../../tables/')
            elif name == "xl/worksheets/_rels/sheet2.xml.rels":
                directory, _, filename = part.rpartition("/")
                name = f"{directory}/_rels/{filename}.rels".lstrip("/")
            elif name == "xl/_rels/workbook.xml.rels":
                content = content.replace(
                    b'Target="worksheets/sheet1.xml"', b'Target="worksheets/reports/custom.xml"'
                ).replace(b'Target="worksheets/sheet2.xml"', f'Target="{escape(target)}"'.encode())
            elif name == "[Content_Types].xml":
                content = content.replace(
                    b'PartName="/xl/worksheets/sheet1.xml"',
                    b'PartName="/xl/worksheets/reports/custom.xml"',
                ).replace(
                    b'PartName="/xl/worksheets/sheet2.xml"',
                    f'PartName="/{escape(part)}"'.encode(),
                )
            result.writestr(name, content)
    return output.getvalue()


def _with_pivot_package(
    data: bytes,
    *,
    source: str,
    output_sheet: int,
) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source_archive, ZipFile(output, "w") as target:
        names = set(source_archive.namelist())
        for name in source_archive.namelist():
            content = source_archive.read(name)
            if name == "xl/workbook.xml":
                content = content.replace(
                    b"</workbook>",
                    b'<pivotCaches><pivotCache cacheId="1" r:id="rId99"/></pivotCaches></workbook>',
                )
            elif name == "xl/_rels/workbook.xml.rels":
                content = content.replace(
                    b"</Relationships>",
                    b'<Relationship Id="rId99" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/pivotCacheDefinition" Target="pivotCache/pivotCacheDefinition1.xml"/></Relationships>',
                )
            elif name == f"xl/worksheets/sheet{output_sheet}.xml":
                content = content.replace(
                    b"</worksheet>",
                    b'<pivotTableParts count="1"><pivotTablePart r:id="rId1"/></pivotTableParts></worksheet>',
                )
            elif name == "xl/tables/table1.xml":
                content = content.replace(
                    b'<autoFilter ref="A1:A2"/>',
                    b'<autoFilter ref="A1:A2"><sortState ref="A2:A2"><sortCondition ref="A2:A2" descending="1"/></sortState></autoFilter>',
                )
            elif name == "[Content_Types].xml":
                content = content.replace(
                    b"</Types>",
                    b'<Override PartName="/xl/pivotCache/pivotCacheDefinition1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheDefinition+xml"/><Override PartName="/xl/pivotCache/pivotCacheRecords1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheRecords+xml"/><Override PartName="/xl/pivotTables/pivotTable1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.pivotTable+xml"/></Types>',
                )
            target.writestr(name, content)
        relationships = f"xl/worksheets/_rels/sheet{output_sheet}.xml.rels"
        if relationships not in names:
            target.writestr(
                relationships,
                b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/pivotTable" Target="../pivotTables/pivotTable1.xml"/></Relationships>',
            )
        target.writestr(
            "xl/pivotCache/pivotCacheDefinition1.xml",
            f'<pivotCacheDefinition xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><cacheSource type="worksheet"><worksheetSource {source}/></cacheSource></pivotCacheDefinition>',
        )
        target.writestr(
            "xl/pivotCache/_rels/pivotCacheDefinition1.xml.rels",
            b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/pivotCacheRecords" Target="pivotCacheRecords1.xml"/></Relationships>',
        )
        target.writestr(
            "xl/pivotCache/pivotCacheRecords1.xml",
            b'<pivotCacheRecords xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="0"/>',
        )
        target.writestr(
            "xl/pivotTables/pivotTable1.xml",
            b'<pivotTableDefinition xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" name="Pivot" cacheId="1"><location ref="A1:B4" firstHeaderRow="1" firstDataRow="2" firstDataCol="1"/></pivotTableDefinition>',
        )
        target.writestr(
            "xl/pivotTables/_rels/pivotTable1.xml.rels",
            b'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            b'<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
            b'relationships/pivotCacheDefinition" '
            b'Target="../pivotCache/pivotCacheDefinition1.xml"/>'
            b"</Relationships>",
        )
    return output.getvalue()


def test_formula_groups_reject_partial_array_and_spill_changes() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", formula="=SEQUENCE(2)")
    worksheet.write("A2", number=2)
    source_bytes = source.to_bytes()

    array = replace_sheet_xml(
        source_bytes,
        lambda xml: xml.replace('<c r="A1" cm="1">', '<c r="A1">').replace(
            'ref="A1"', 'ref="A1:A2"'
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(array)
    sheet = workbook.worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"array formula"):
        sheet.write("A2", number=3)
    with pytest.raises(ValueError, match="array formula"):
        sheet.range("A2:B3").clear()
    with pytest.raises(ValueError, match="array formula"):
        sheet.fill_range("A2:B3", value=ruxcel.Formula("=3", 3))
    assert sheet.cell("A2").number == 2
    assert sheet.cell("B3").type is ruxcel.CellType.EMPTY

    # Act
    sheet.range("A1:A2").clear()
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())

    # Assert
    for current in sheet, reopened.worksheet("Report"):
        assert current.cell("A1").type is ruxcel.CellType.EMPTY
        assert current.cell("A2").type is ruxcel.CellType.EMPTY

    # Arrange
    spill = replace_sheet_xml(
        source_bytes,
        lambda xml: xml.replace('ref="A1"', 'ref="A1:A2"'),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(spill)
    sheet = workbook.worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"spill formula"):
        sheet.write("A2", number=3)
    with pytest.raises(ValueError, match="spill formula"):
        sheet.range("A2:B3").fill(ruxcel.Formula("=3", 3))
    assert sheet.cell("A2").number == 2
    assert sheet.cell("B3").type is ruxcel.CellType.EMPTY

    # Act
    sheet.cell("A1").clear()

    # Assert
    assert (
        ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report").cell("A1").type
        is ruxcel.CellType.EMPTY
    )


def test_clear_spill_anchor_keeps_styles_outside_range() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1", formula="=SEQUENCE(3)")
    sheet.write("A3", number=3, style=ruxcel.Style(number_format="0.000"))
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace('ref="A1"', 'ref="A1:A3"'))
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    report = workbook.worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match="spill formula"):
        report.range("A2:A3").clear()
    assert _number_and_format(report.cell("A3")) == (3, "0.000")

    # Act
    report.range("A1:A1").clear()
    output = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    for current in report, restored:
        assert current.cell("A1").type is ruxcel.CellType.EMPTY
        assert current.cell("A3").type is ruxcel.CellType.EMPTY
        assert current.cell("A3").style.number_format == "0.000"
    assert _xml_values_formats_and_bold(output) == {"A3": (None, "0.000", False)}


def test_editing_shared_formula_materializes_the_group() -> None:
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", formula="=A3")
    worksheet.write("A2", formula="=A4")
    shared = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<f>A3</f>", '<f t="shared" ref="A1:A2" si="0">A3</f>').replace(
            "<f>A4</f>", '<f t="shared" si="0"/>'
        ),
    )

    workbook = ruxcel.Workbook.open_edit_bytes(shared)
    workbook.worksheet("Report").write("A2", number=3)
    result = workbook.to_bytes()

    with ZipFile(BytesIO(result)) as archive:
        assert b't="shared"' not in archive.read("xl/worksheets/sheet1.xml")
    reopened = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")
    assert reopened.cell("A1").formula.expression == "=A3"
    assert reopened.cell("A2").number == 3


def test_shared_formula_with_utf8_sheet_name_reads_and_materializes() -> None:
    for sheet_name in ("Café", "Report"):
        # Arrange
        def mark_shared(xml: str, sheet_name: str = sheet_name) -> str:
            return xml.replace(
                f"<f>'{sheet_name}'!C1</f>",
                f'<f t="shared" ref="A1:B1" si="0">\'{sheet_name}\'!C1</f>',
            ).replace(f"<f>'{sheet_name}'!D1</f>", '<f t="shared" si="0"/>')

        source = ruxcel.Workbook.new()
        worksheet = source.add_worksheet(sheet_name)
        worksheet.write("A1", formula=f"='{sheet_name}'!C1")
        worksheet.write("B1", formula=f"='{sheet_name}'!D1")
        shared = replace_sheet_xml(source.to_bytes(), mark_shared)

        # Act
        read = ruxcel.Workbook.open_read_bytes(shared).worksheet(sheet_name)

        # Assert
        assert read.cell("B1").formula.expression == f"='{sheet_name}'!D1"
        with ruxcel.scan_batches(
            shared,
            sheet=sheet_name,
            config=ruxcel.BatchConfig(start_column="B", end_column="B"),
        ) as batches:
            assert next(batches).rows[0][0].formula == f"='{sheet_name}'!D1"

        # Act
        edited = ruxcel.Workbook.open_edit_bytes(shared)
        edited.worksheet(sheet_name).write("B1", number=5)
        reopened = ruxcel.Workbook.open_read_bytes(edited.to_bytes()).worksheet(sheet_name)

        # Assert
        assert reopened.cell("A1").formula.expression == f"='{sheet_name}'!C1"
        assert reopened.cell("B1").number == 5


def _shared_formula_xml(xml: str, last: str) -> str:
    return xml.replace("<f>", f'<f t="shared" ref="A1:{last}" si="0">', 1).replace(
        "<f>0</f>", '<f t="shared" si="0"/>'
    )


def test_shared_formula_translates_only_relative_a1_coordinates() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=10)
    other = source.add_worksheet("Other")
    source.add_worksheet("Café 'Q2' report").write_matrix(
        "A1",
        [["A2"], [7]],
        table=ruxcel.TableSpec(header_first_row=True, name="A1048577"),
    )
    suffix = '+SUM(A1048577[A2])+SUM(A1048577)+$F$5+LEN("A2 ""B3""")'
    anchor = "=LOG10(Report!a2)+SUM('Café ''Q2'' report'!$C3:D$4)" + suffix
    other.write("A1", formula=anchor)
    for address in ("B1", "A2", "B2"):
        other.write(address, formula="=0")
    other.write("C1", formula=ruxcel.Formula("=IF(1<2,10,20)", 10))
    other.write("D1", link="https://example.com")
    data = replace_zip_part(
        source.to_bytes(),
        "xl/worksheets/sheet2.xml",
        lambda xml: _shared_formula_xml(xml, "B2"),
    )
    config = ruxcel.BatchConfig(end_column="B", batch_size=1)

    # Act
    original = ruxcel.Workbook.open_read_bytes(data).worksheet("Other")
    addresses = ("A1", "B1", "A2", "B2")
    values = [original.cell(address).value for address in addresses]
    with ruxcel.scan_batches(data, sheet="Other", config=config) as batches:
        streamed = [cell.formula for batch in batches for row in batch.rows for cell in row]
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Report").insert_rows(2)
    updated = edited.worksheet("Other")
    immediate = [updated.cell(address).formula.expression for address in addresses]
    outputs = edited.to_bytes(), edited.to_bytes()

    # Assert
    expected = [
        anchor,
        "=LOG10(Report!b2)+SUM('Café ''Q2'' report'!$C3:E$4)" + suffix,
        "=LOG10(Report!a3)+SUM('Café ''Q2'' report'!$C4:D$4)" + suffix,
        "=LOG10(Report!b3)+SUM('Café ''Q2'' report'!$C4:E$4)" + suffix,
    ]
    assert values == expected
    assert [original.cell(address).formula.expression for address in addresses] == expected
    assert streamed == expected
    assert original.cell("C1").formula.expression == "=IF(1<2,10,20)"
    assert original.cell("C1").formula.cached_value == 10
    assert original.cell("D1").link.url == "https://example.com"
    shifted = [
        "=LOG10(Report!a3)+SUM('Café ''Q2'' report'!$C3:D$4)" + suffix,
        "=LOG10(Report!b3)+SUM('Café ''Q2'' report'!$C3:E$4)" + suffix,
        "=LOG10(Report!a4)+SUM('Café ''Q2'' report'!$C4:D$4)" + suffix,
        "=LOG10(Report!b4)+SUM('Café ''Q2'' report'!$C4:E$4)" + suffix,
    ]
    assert immediate == shifted
    for output in outputs:
        restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Other")
        assert [restored.cell(address).formula.expression for address in addresses] == shifted
        assert restored.cell("C1").formula.cached_value == 10
        assert restored.cell("D1").link.url == "https://example.com"
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert xml.find(".//{*}f[@t='shared']") is None
        for address, expression in zip(addresses, shifted, strict=True):
            assert xml.findtext(f".//{{*}}c[@r='{address}']/{{*}}f") == expression[1:]


def _shared_formula_pair(anchor: str, follower: str) -> bytes:
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1", formula=anchor)
    sheet.write(follower, formula="=0")
    return replace_sheet_xml(source.to_bytes(), lambda xml: _shared_formula_xml(xml, follower))


def test_range_clear_keeps_shared_formula_outside_range() -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_shared_formula_pair("=C1+1", "A4"))
    sheet = workbook.worksheet("Report")

    # Act
    sheet.range("A1:B3").clear()
    output = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.cell("A1").type is ruxcel.CellType.EMPTY
        assert current.cell("A4").formula.expression == "=C4+1"
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.find(".//{*}f[@t='shared']") is None
    assert xml.findtext(".//{*}c[@r='A4']/{*}f") == "C4+1"


@pytest.mark.parametrize("tag", ["other:sheet", "sheet"])
def test_shared_formula_ignores_sheets_in_workbook_extensions(tag: str) -> None:
    # Arrange
    shared = _shared_formula_pair("=SUM(C1:Report!D7)", "A2")
    extension = (
        '<extLst><ext uri="{12345678-ABCD-EF01-2345-6789ABCD1234}" xmlns:other="urn:other">'
        f'<{tag} name="C1" r:id="rId1"/></ext></extLst>'
    )
    data = replace_zip_part(
        shared,
        "xl/workbook.xml",
        lambda xml: xml.replace("</workbook>", extension + "</workbook>"),
    )
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data)
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = next(batches).rows[1][0].formula
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Report").write("A1", number=10)
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    expected = "=SUM(C2:Report!D8)"
    assert opened.worksheet("Report").cell("A2").formula.expression == streamed == expected
    assert restored.worksheet("Report").cell("A2").formula.expression == expected
    for book in (opened, edited, restored):
        with pytest.raises(ValueError, match="worksheet not found: C1"):
            book.worksheet("C1")
    with (
        pytest.raises(ValueError, match="worksheet not found: C1"),
        ruxcel.scan_batches(data, sheet="C1", config=config) as batches,
    ):
        next(batches)
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert sheet.findtext(".//{*}c[@r='A2']/{*}f") == expected[1:]


def test_shared_formula_preserves_3d_sheet_names_and_defined_names() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    source.add_worksheet("Q1").write("B1", number=1)
    source.add_worksheet("Q2").write("B1", number=2)
    report.write("B1", number=7)
    report.write("A1", formula=r"=SUM(Q1:Q2!B1)+\A1+B1")
    report.write("A2", formula="=0")
    shared = replace_sheet_xml(source.to_bytes(), lambda xml: _shared_formula_xml(xml, "A2"))
    data = replace_zip_part(
        shared,
        "xl/workbook.xml",
        lambda xml: xml.replace(
            "</sheets>",
            r'</sheets><definedNames><definedName name="\A1">'
            "Report!$B$1</definedName></definedNames>",
        ),
    )
    config = ruxcel.BatchConfig(end_column="A")
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    follower = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A2")
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = next(batches).rows[1][0].formula
    with pytest.raises(ValueError, match="insert_rows"):
        edited.worksheet("Q1").insert_rows(1)
    edited.worksheet("Report").write("A1", number=10)
    output = edited.to_bytes()

    # Assert
    expected = r"=SUM(Q1:Q2!B2)+\A1+B2"
    assert follower.value == follower.formula.expression == streamed == expected
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.findtext(".//{*}c[@r='A2']/{*}f") == expected[1:]


@pytest.mark.parametrize("prefixed", [False, True], ids=["conditional-format", "prefixed"])
def test_shared_formula_reads_only_sheet_data_cells(prefixed: bool) -> None:
    # Arrange
    data = _shared_formula_pair("=LOG10(C1)", "A2")
    extension = (
        '<extLst><ext uri="{78C0D931-6437-407d-A8EE-F0AAD7539E65}" '
        'xmlns:x14="http://schemas.microsoft.com/office/spreadsheetml/2009/9/main" '
        'xmlns:xm="http://schemas.microsoft.com/office/excel/2006/main">'
        "<x14:conditionalFormattings><x14:conditionalFormatting>"
        '<x14:cfRule type="expression" priority="1"><xm:f>A1&gt;0</xm:f></x14:cfRule>'
        "<xm:sqref>A1:A2</xm:sqref></x14:conditionalFormatting>"
        "</x14:conditionalFormattings></ext></extLst>"
    )
    data = replace_sheet_xml(
        data, lambda xml: xml.replace("</worksheet>", f"{extension}</worksheet>")
    )
    if prefixed:
        data = replace_sheet_xml(
            data, lambda xml: ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode")
        )
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    original = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    edited = ruxcel.Workbook.open_edit_bytes(data)
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = [row[0].formula for batch in batches for row in batch.rows]
    edited.worksheet("Report").write("A1", number=10)
    output = edited.to_bytes()

    # Assert
    assert original.cell("A2").formula.expression == "=LOG10(C2)"
    assert streamed == ["=LOG10(C1)", "=LOG10(C2)"]
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.findtext(".//{*}c[@r='A2']/{*}f") == "LOG10(C2)"
    assert xml.findtext(".//{*}cfRule/{*}f") == "A1>0"


def test_scan_batches_ignores_extension_text_in_shared_formula_and_number() -> None:
    # Arrange
    shared = _shared_formula_pair("=LOG10(C1)", "A2")
    extension = (
        '<extLst><ext uri="{12345678-ABCD-EF01-2345-6789ABCD1234}" xmlns:other="urn:other">'
        "<other:t>9</other:t></ext></extLst>"
    )
    data = replace_sheet_xml(
        shared,
        lambda xml: xml.replace(
            "</f></c>",
            f'</f><v>0</v>{extension}</c><c r="B1"><v>7</v>{extension}</c>',
            1,
        ),
    )
    config = ruxcel.BatchConfig(end_column="B")

    # Act
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        rows = next(batches).rows
    original = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")
    sheet.write("C1", number=10)
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert_package_relationships(saved)
    assert rows[0][0].formula == "=LOG10(C1)"
    assert rows[0][0].cached_value == "0"
    assert rows[0][1].number == 7
    assert rows[1][0].formula == "=LOG10(C2)"
    for report in original, sheet, restored:
        assert report.cell("A1").formula.expression == "=LOG10(C1)"
        assert report.cell("A1").formula.cached_value == 0
        assert report.cell("B1").number == 7
        assert report.cell("A2").formula.expression == "=LOG10(C2)"
    assert restored.cell("C1").number == 10


@pytest.mark.parametrize("inline", [False, True], ids=["shared", "inline"])
@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("<r><rPr><b/></rPr><t>_x00</t></r><r><t>41_</t></r>", "_x0041_"),
        ("<t>_x00<![CDATA[41]]>_</t>", "A"),
        ("<r><t>_x005F_x0041_</t></r><r><t>_x0001_</t></r>", "_x0041_\x01"),
    ],
    ids=["separate-runs", "split-cdata", "escaped-and-control"],
)
def test_spreadsheet_text_decodes_each_run_once(inline: bool, content: str, expected: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="example")
    if inline:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        workbook.worksheet("Report").write("A1", text="example")
    part = "xl/worksheets/sheet1.xml" if inline else "xl/sharedStrings.xml"
    data = replace_zip_part(
        workbook.to_bytes(), part, lambda xml: xml.replace("<t>example</t>", content)
    )

    # Act
    original = ruxcel.Workbook.open_read_bytes(data)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Report").write("B1", number=1)
    resaved = edited.to_bytes()
    with ruxcel.scan_batches(
        data, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
    ) as batches:
        streamed = next(batches).rows[0][0]

    # Assert
    assert streamed.value == expected
    for book in original, edited, ruxcel.Workbook.open_read_bytes(resaved):
        assert book.worksheet("Report").cell("A1").value == expected
    assert_package_relationships(resaved)
    with ZipFile(BytesIO(resaved)) as archive:
        assert content.encode() in archive.read(part)


def test_scan_batches_reads_inline_text_and_runs_without_phonetic_hints() -> None:
    # Arrange
    shared = _shared_formula_pair("=LOG10(C1)", "A2")
    row = (
        '<row r="3"><c r="A3" t="inlineStr"><is><t>東京</t><rPh sb="0" eb="2">'
        '<s:t xmlns:s="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        "とうきょう</s:t>"
        '</rPh><phoneticPr fontId="0"/></is></c>'
        '<c r="B3" t="inlineStr"><is><r><t>東</t></r><r><t>京</t></r></is></c></row>'
    )
    data = replace_sheet_xml(shared, lambda xml: xml.replace("</sheetData>", f"{row}</sheetData>"))
    config = ruxcel.BatchConfig(start_row=3, end_column="B")

    # Act
    original = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = [cell.value for cell in next(batches).rows[0]]

    # Assert
    assert [original.cell(address).value for address in ("A3", "B3")] == ["東京", "東京"]
    assert streamed == ["東京", "東京"]


@pytest.mark.parametrize(
    ("anchor", "address", "expected"),
    [
        ("=SUM(C1:Report!D7)", "A2", "=SUM(C2:Report!D8)"),
        ("=SUM(C1:'Report'!D7)", "A2", "=SUM(C2:'Report'!D8)"),
        ("=SUM([book.xlsx]Q1:Q2!B1)", "A2", "=SUM([book.xlsx]Q1:Q2!B2)"),
        ("=SUM('Q1:Q2'!B1)", "A2", "=SUM('Q1:Q2'!B2)"),
        ("= LOG10(B1) ", "A2", "= LOG10(B2) "),
        ("=A999999999999999999999999+B1", "A2", "=A999999999999999999999999+B2"),
        ("=SUM(3:$5)+SUM($D:F)", "A2", "=SUM(4:$5)+SUM($D:F)"),
        ("=SUM($3:5)+SUM(d:$F)", "B1", "=SUM($3:5)+SUM(e:$F)"),
        ("=XFC1048575+$XFD$1048576", "B2", "=XFD1048576+$XFD$1048576"),
    ],
)
def test_shared_formula_materializes_relative_references(
    anchor: str, address: str, expected: str
) -> None:
    # Arrange
    data = _shared_formula_pair(anchor, address)
    config = ruxcel.BatchConfig(start_column=address[0], end_column=address[0])

    # Act
    follower = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell(address)
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = next(batches).rows[-1][0].formula
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Report").write("A1", number=10)
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert follower.value == follower.formula.expression == streamed == expected
    assert restored.cell(address).formula.expression == expected
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.findtext(f".//{{*}}c[@r='{address}']/{{*}}f") == expected[1:]


@pytest.mark.parametrize(
    ("anchor", "address"),
    [
        ("=A1048576", "A2"),
        ("=SUM(A1:XFD2)", "B1"),
        ("=SUM(2:1048576)", "A2"),
        ("=SUM(XFD:XFD)", "B1"),
    ],
)
def test_shared_formula_rejects_shift_outside_worksheet(anchor: str, address: str) -> None:
    # Arrange
    data = _shared_formula_pair(anchor, address)
    config = ruxcel.BatchConfig(end_column="B")
    failure = rf"Report!{address}.*shared formula reference moved outside worksheet"

    # Act / Assert
    with pytest.raises(OSError, match=rf"open_read.*{failure}"):
        ruxcel.Workbook.open_read_bytes(data)
    with (
        ruxcel.scan_batches(data, sheet="Report", config=config) as batches,
        pytest.raises(ValueError, match=rf"scan_batches.*{failure}"),
    ):
        list(batches)


@pytest.mark.parametrize(
    ("before", "after", "address"),
    [
        ('si="0"/>', 'si="1"/>', "A2"),
        (' si="0"', "", "A1"),
        (' si="0"/>', "/>", "A2"),
        ('si="0"/>', 'si="x"/>', "A2"),
        ('ref="A1:A2"', 'ref="A1"', "A2"),
        ('ref="A1:A2"', 'ref="A2"', "A1"),
        ("B1</f>", "</f>", "A1"),
        ("B1</f>", "   </f>", "A1"),
        ('si="0"/>', 'si="0" ref="A2">B2</f>', "A2"),
    ],
    ids=[
        "orphan",
        "missing-indices",
        "missing-follower-index",
        "invalid-index",
        "follower-outside-range",
        "anchor-outside-range",
        "empty-anchor",
        "whitespace-anchor",
        "duplicate-anchor",
    ],
)
def test_shared_formula_rejects_invalid_groups(before: str, after: str, address: str) -> None:
    # Arrange
    shared = _shared_formula_pair("=B1", "A2")
    data = replace_sheet_xml(shared, lambda xml: xml.replace(before, after))

    # Act / Assert
    _assert_invalid_shared_formula(data, address)


@pytest.mark.parametrize("address", ["A2", "B1"])
def test_shared_formula_rejects_follower_before_anchor(address: str) -> None:
    # Arrange
    shared = _shared_formula_pair("=LOG10(C1)", address)
    follower = '<f t="shared" si="0"/>'
    anchor = f'<f t="shared" ref="A1:{address}" si="0">'
    data = replace_sheet_xml(
        shared,
        lambda xml: xml.replace(follower, f"{anchor}LOG10(C2)</f>").replace(
            f"{anchor}LOG10(C1)</f>", follower
        ),
    )

    # Act / Assert
    _assert_invalid_shared_formula(data, "A1", column=address[0])


def _assert_invalid_shared_formula(data: bytes, address: str, column: str = "A") -> None:
    config = ruxcel.BatchConfig(start_column=column, end_column=column)
    failure = rf"Report!{address}.*shared"

    with pytest.raises(OSError, match=rf"open_read.*{failure}"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=rf"open_edit.*{failure}"):
        ruxcel.Workbook.open_edit_bytes(data)
    with (
        ruxcel.scan_batches(data, sheet="Report", config=config) as batches,
        pytest.raises(ValueError, match=rf"scan_batches.*{failure}"),
    ):
        list(batches)


def test_insert_rows_updates_a1_references() -> None:
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    other = workbook.add_worksheet("Other")
    report.write("A1", number=1)
    report.write("A2", formula="=$A1+A$2+$A$2")
    other.write("A1", formula="=Report!A2")

    with pytest.raises(ValueError, match="commit"):
        report.insert_rows(2)
    workbook.commit()
    report.insert_rows(2, count=2)

    assert report.cell("A4").formula.expression == "=$A1+A$4+$A$4"
    assert other.cell("A1").formula.expression == "=Report!A4"
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())
    assert reopened.worksheet("Report").cell("A4").formula.expression == "=$A1+A$4+$A$4"


@pytest.mark.parametrize(
    ("sheet", "table_name", "formula", "expected"),
    [
        ("Data", "Items", "=SUM(Items[Q2])", "=SUM(Items[Q2])"),
        ("Data", "A1048577", "=SUM(A1048577[Q2])+A2", "=SUM(A1048577[Q2])+A3"),
        ("Data", "R2C", "=SUM(R2C[-1])+A2", "=SUM(R2C[-1])+A3"),
        ("Data", "RC", "=SUM(RC[-1])+A2", "=SUM(RC[-1])+A3"),
        ("Data", "R2C1", "=SUM(R2C1[Q2])+A2", "=SUM(R2C1[Q2])+A3"),
        ("Data", "Items", "=SUM(Items[Amount])+Data!A2", "=SUM(Items[Amount])+Data!A3"),
        ("Data", "Items", "=SUM(Items[[#Data],[Q2]])+A2", "=SUM(Items[[#Data],[Q2]])+A3"),
        ("Café", "Items", "='Café'!A2", "='Café'!A3"),
        ("Café", "Items", "='CAFÉ'!A2", "='CAFÉ'!A3"),
        ("Data", "Items", "=Data!$A$2:$B4", "=Data!$A$3:$B5"),
        ("Data", "Items", "=A2+Data!A2+'A2+Data'!A2", "=A3+Data!A3+'A2+Data'!A2"),
        ("Data", "Items", "=SUM('Data'!$A$2:'Data'!$B$4)", "=SUM('Data'!$A$3:'Data'!$B$5)"),
        ("Data", "Items", '=R2C1_total+A2&"R2C1"', '=R2C1_total+A3&"R2C1"'),
        (
            "Data",
            "Items",
            '="text ""[book]Data!A2# INDIRECT("" "&A2',
            '="text ""[book]Data!A2# INDIRECT("" "&A3',
        ),
    ],
)
def test_insert_rows_shifts_only_a1_references(
    sheet: str,
    table_name: str,
    formula: str,
    expected: str,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    data = workbook.add_worksheet(sheet)
    catalog = workbook.add_worksheet("A2+Data")
    catalog.write_matrix(
        "A1",
        [["Q2", "Amount", "-1"], [10, 20, 30]],
        table=ruxcel.TableSpec(header_first_row=True, name=table_name),
    )
    data.write("A2", number=42)
    data.write("B1", formula=formula)
    workbook.commit()

    # Act
    data.insert_rows(2)
    shifted = data.cell("B1").formula.expression
    output = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    assert shifted == expected
    assert reopened.worksheet(sheet).cell("B1").formula.expression == expected
    assert reopened.worksheet(sheet).cell("A3").number == 42
    assert reopened.worksheet("A2+Data").table(table_name).top_left.value == "Q2"
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.findtext(".//{*}c[@r='B1']/{*}f") == expected[1:]


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("target", "expected"),
    [
        ("Straße", "='Straße'!A3+'Strasse'!A2+'STRASSE'!A2"),
        ("Strasse", "='Straße'!A2+'Strasse'!A3+'STRASSE'!A3"),
    ],
)
def test_insert_rows_distinguishes_case_folded_sheets(
    opened: bool,
    target: str,
    expected: str,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Straße").write("A2", number=10)
    workbook.add_worksheet("Strasse").write("A2", number=20)
    other = workbook.add_worksheet("Other")
    other.write("C1", formula="='Straße'!A2+'Strasse'!A2+'STRASSE'!A2")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    workbook.commit()

    # Act
    workbook.worksheet(target).insert_rows(2)
    shifted = workbook.worksheet("Other").cell("C1").formula.expression
    output = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    assert shifted == expected
    assert reopened.worksheet("Other").cell("C1").formula.expression == expected
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet3.xml"))
    assert xml.findtext(".//{*}c[@r='C1']/{*}f") == expected[1:]


@pytest.mark.parametrize("name", ["A1048577", "A0"])
def test_insert_rows_preserves_whole_table_reference_outside_a1_grid(name: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    data = workbook.add_worksheet("Data")
    report = workbook.add_worksheet("Report")
    report.write_matrix(
        "A3",
        [["Amount"], [10]],
        table=ruxcel.TableSpec(header_first_row=True, name=name),
    )
    report.write("A1", formula=f"=SUM({name})+Data!A2")
    data.write("A2", number=42)
    workbook.commit()

    # Act
    data.insert_rows(2)
    shifted = report.cell("A1").formula.expression
    output = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    expected = f"=SUM({name})+Data!A3"
    assert shifted == expected
    assert reopened.worksheet("Report").cell("A1").formula.expression == expected
    assert reopened.worksheet("Report").table(name).top_left.value == "Amount"
    assert reopened.worksheet("Data").cell("A3").number == 42
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert xml.findtext(".//{*}c[@r='A1']/{*}f") == expected[1:]


@pytest.mark.parametrize(
    ("format_from", "number_format", "bold", "height"),
    [("above", "0.000", True, 21), ("below", "0.0000", False, 32)],
)
def test_open_edit_insert_rows_inherits_direct_style_and_height(
    format_from: Literal["above", "below"],
    number_format: str,
    bold: bool,
    height: int,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    header_style = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    sheet.write("A1", number=10, style=header_style)
    sheet.write("A2", number=20, style=ruxcel.Style(number_format="0.0000"))
    sheet.set_row_height(1, 21)
    sheet.set_row_height(2, 32)
    other = source.add_worksheet("Other")
    other.write("A2", number=30, style=ruxcel.Style(number_format="0.00000"))
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")

    # Act
    report.insert_rows(2, format_from=format_from)
    immediate = [report.cell(f"A{row}") for row in (1, 2, 3)]
    heights = [report.row_height(row) for row in (1, 2, 3)]
    outputs = edited.to_bytes(), edited.to_bytes()
    reopened = [ruxcel.Workbook.open_read_bytes(output) for output in outputs]

    # Assert
    assert heights == [21, height, 32]
    restored: list[list[ruxcel.Cell]] = []
    for book in reopened:
        result = book.worksheet("Report")
        restored.append([result.cell(f"A{row}") for row in (1, 2, 3)])
        assert [result.row_height(row) for row in (1, 2, 3)] == heights
        assert _number_and_format(book.worksheet("Other").cell("A2")) == (30, "0.00000")
    for header, inserted, moved in (immediate, *restored):
        assert _number_and_format(header) == (10, "0.000")
        assert header.style.font is not None
        assert header.style.font.bold is True
        assert inserted.type is ruxcel.CellType.EMPTY
        assert inserted.style.number_format == number_format
        assert inserted.style.font is not None
        assert inserted.style.font.bold is bold
        assert _number_and_format(moved) == (20, "0.0000")
        assert moved.style.font is not None
        assert moved.style.font.bold is False
    for output in outputs:
        assert_package_relationships(output)
        assert _xml_values_formats_and_bold(output) == {
            "A1": ("10", "0.000", True),
            "A2": (None, number_format, bold),
            "A3": ("20", "0.0000", False),
        }
        assert _xml_values_formats_and_bold(output, sheet=2) == {"A2": ("30", "0.00000", False)}


@pytest.mark.parametrize("variant", ["sheetData", "row", "c", "all", "r-last"])
def test_open_edit_insert_rows_preserves_order_and_layout(variant: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", number=10, style=ruxcel.Style(number_format="0.000"))
    report.write("A2", number=20, style=ruxcel.Style(number_format="0.0000"))
    report.write("C2", number=22)
    report.set_row_height(1, 21)
    report.set_row_height(2, 32)
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"

    def vary_xml(xml: str) -> str:
        if variant == "all":
            return ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode")
        if variant == "r-last":
            for index in (1, 2):
                xml = xml.replace(f'<row r="{index}" ', "<row ").replace(
                    'customHeight="1">', f'customHeight="1" r="{index}">', 1
                )
            return xml
        return (
            xml.replace("<worksheet ", f'<worksheet xmlns:m="{namespace}" ')
            .replace(f"<{variant}>", f"<m:{variant}>")
            .replace(f"<{variant} ", f"<m:{variant} ")
            .replace(f"</{variant}>", f"</m:{variant}>")
        )

    data = replace_sheet_xml(source.to_bytes(), vary_xml)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    sheet.insert_rows(2, format_from="above")
    sheet.write("B3", number=21)
    outputs = edited.to_bytes(), edited.to_bytes()

    # Assert
    for output in outputs:
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        (rows,) = xml.findall(f"{{{namespace}}}sheetData")
        assert [(row.tag, row.attrib["r"], row.attrib.get("ht")) for row in rows] == [
            (f"{{{namespace}}}row", "1", "21"),
            (f"{{{namespace}}}row", "2", "21"),
            (f"{{{namespace}}}row", "3", "32"),
        ]
        assert [[cell.attrib["r"] for cell in row] for row in rows] == [
            ["A1"],
            ["A2"],
            ["A3", "B3", "C3"],
        ]
        assert all(cell.tag == f"{{{namespace}}}c" for row in rows for cell in row)
        assert rows[2][1].findtext(f"{{{namespace}}}v") == "21"
        reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        assert [reopened.row_height(row) for row in (1, 2, 3)] == [21, 21, 32]
        assert _number_and_format(reopened.cell("A1")) == (10, "0.000")
        assert reopened.cell("A2").type is ruxcel.CellType.EMPTY
        assert reopened.cell("A2").style.number_format == "0.000"
        assert _number_and_format(reopened.cell("A3")) == (20, "0.0000")
        assert [reopened.cell(address).number for address in ("B3", "C3")] == [21, 22]


@pytest.mark.parametrize("omit", [(), (1,), (1, 2)], ids=["explicit", "implicit-first", "implicit"])
def test_open_edit_infers_row_numbers_for_writes_and_insertion(omit: tuple[int, ...]) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", number=5, style=ruxcel.Style(number_format="0.000"))
    report.write("A2", number=8, style=ruxcel.Style(number_format="0.0000"))
    report.set_row_height(1, 21)
    report.set_row_height(2, 32)

    def omit_row_numbers(xml: str) -> str:
        for index in omit:
            xml = xml.replace(f'<row r="{index}" ', "<row ")
        return xml

    data = replace_sheet_xml(source.to_bytes(), omit_row_numbers)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    initial = sheet.row_height(1), sheet.row_height(2)
    sheet.write("B1", number=7)
    written = edited.to_bytes()
    edited.commit()
    sheet.insert_rows(2, format_from="above")
    inserted = edited.to_bytes()
    edited.commit()
    sheet.insert_rows(1, format_from="below")
    shifted = edited.to_bytes()

    # Assert
    assert initial == (21, 32)
    for output, first, heights in (
        (written, 1, [21, 32]),
        (inserted, 1, [21, 21, 32]),
        (shifted, 2, [21, 21, 21, 32]),
    ):
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        rows = xml.findall("{*}sheetData/{*}row")
        assert [int(row.attrib["ht"]) for row in rows] == heights
        for index, row in enumerate(rows, start=1):
            assert row.get("r", str(index)) == str(index)
            assert row[0].attrib["r"] == f"A{index}"
        reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        assert [reopened.row_height(i + 1) for i in range(len(rows))] == heights
        assert reopened.cell(f"A{first}").number == 5
        assert reopened.cell(f"B{first}").number == 7
        assert _number_and_format(reopened.cell(f"A{len(rows)}")) == (8, "0.0000")
    blank = ruxcel.Workbook.open_read_bytes(inserted).worksheet("Report").cell("A2")
    assert blank.type is ruxcel.CellType.EMPTY
    assert blank.style.number_format == "0.000"


@pytest.mark.parametrize(
    "extension",
    ["<m:extLst/>", '<m:extLst><m:ext uri="urn:example"/></m:extLst>'],
    ids=["empty", "with-extension"],
)
def test_open_edit_appends_cell_before_row_extension(extension: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A1", number=1)
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<worksheet ", f'<worksheet xmlns:m="{namespace}" ').replace(
            "</row>", f"{extension}</row>"
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Report").write("B1", number=2)
    output = edited.to_bytes()

    # Assert
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    (row,) = xml.findall(f"{{{namespace}}}sheetData/{{{namespace}}}row")
    assert [(item.tag, item.get("r")) for item in row] == [
        (f"{{{namespace}}}c", "A1"),
        (f"{{{namespace}}}c", "B1"),
        (f"{{{namespace}}}extLst", None),
    ]
    assert ruxcel.Workbook.open_read_bytes(output).worksheet("Report").cell("B1").number == 2


def test_open_edit_inserts_into_empty_row_without_changing_extension() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    namespaces = {
        "m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "x": "urn:other",
    }
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda _: (
            f'<m:worksheet xmlns:m="{namespaces["m"]}" xmlns:x="urn:other">'
            "<m:sheetData><m:row ht='23' customHeight='1' r='3' /></m:sheetData>"
            '<m:extLst><m:ext uri="{00000000-0000-0000-0000-000000000000}">'
            '<x:sheetData><x:row r="3"><x:c r="B3"/></x:row></x:sheetData>'
            "</m:ext></m:extLst></m:worksheet>"
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    sheet.insert_rows(3)
    sheet.set_row_height(2, 20)
    sheet.write("B4", number=21)
    sheet.write("A4", text="row")
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert_package_relationships(output)
    assert reopened.row_height(2) == 20
    assert reopened.row_height(4) == 23
    assert reopened.cell("A4").value == "row"
    assert reopened.cell("B4").number == 21
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    rows = xml.findall("m:sheetData/m:row", namespaces)
    assert [row.attrib["r"] for row in rows] == ["2", "4"]
    assert [cell.attrib["r"] for cell in rows[1].findall("m:c", namespaces)] == ["A4", "B4"]
    assert rows[1].findtext("m:c/m:is/m:t", namespaces=namespaces) == "row"
    (extension_row,) = xml.findall(".//x:sheetData/x:row", namespaces)
    assert extension_row.attrib["r"] == "3"
    assert extension_row[0].attrib["r"] == "B3"


def test_open_edit_insert_rows_preserves_source_and_patched_styles_after_commit() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    price = ruxcel.Style(number_format="0.0", font=ruxcel.Font(bold=True))
    sheet.write("A2", number=7, style=price)
    sheet.write("B2", formula="=A2", style=ruxcel.Style(number_format="0.0000"))
    sheet.write("B5", number=9, style=ruxcel.Style(number_format="0.00000"))
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")
    report.insert_rows(2, format_from="below")
    report.cell("A3").patch_style(ruxcel.Style(number_format="0.000"))
    edited.commit()

    # Act
    report.insert_rows(3, count=2, format_from="below")
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    for result in report, restored.worksheet("Report"):
        assert result.cell("A2").style.number_format == "0.0"
        for row in (3, 4, 5):
            style = result.cell(f"A{row}").style
            assert style.font is not None
            assert style.font.bold is True
            assert style.number_format == "0.000"
            assert result.cell(f"B{row}").style.number_format == "0.0000"
        assert result.cell("A5").number == 7
        assert result.cell("B5").formula.expression == "=A5"
        assert _number_and_format(result.cell("B8")) == (9, "0.00000")
    assert_package_relationships(output)
    cells = _xml_values_formats_and_bold(output)
    assert cells["A2"] == (None, "0.0", True)
    assert cells["A3"] == cells["A4"] == (None, "0.000", True)
    assert cells["B3"] == cells["B4"] == (None, "0.0000", False)
    assert cells["B5"][1] == "0.0000"


@pytest.mark.parametrize("by_range", [False, True], ids=["cell", "range"])
def test_clear_empty_last_row_allows_insertions(by_range: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")

    # Act
    if by_range:
        report.range("B1048576:C1048576").clear()
    else:
        report.cell("B1048576").clear()
    workbook.commit()
    report.insert_rows(1)
    workbook.commit()
    report.insert_rows(1)
    data = workbook.to_bytes()

    # Assert
    assert _rows_with_heights(data, {}) == {}


@pytest.mark.parametrize("by_range", [False, True], ids=["cell", "range"])
@pytest.mark.parametrize("other_link", [False, True], ids=["last-link", "keep-link"])
def test_clear_last_row_frees_space_for_insertions(by_range: bool, other_link: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.000")
    sheet.write("B1048574", number=7, style=style)
    if other_link:
        sheet.write("C1048574", link="https://keep.example.com")
    sheet.write("B1048576", number=4, style=style)
    sheet.write("C1048576", link="https://old.example.com")
    workbook = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = workbook.worksheet("Report")

    # Act
    if by_range:
        report.range("B1048576:C1048576").clear()
    else:
        report.cell("B1048576").clear()
        report.cell("C1048576").clear()
    workbook.commit()
    report.insert_rows(1)
    workbook.commit()
    report.insert_rows(1)
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    for current in report, restored:
        assert _number_and_format(current.cell("B1048576")) == (7, "0.000")
        if other_link:
            assert current.cell("C1048576").link.url == "https://keep.example.com"
        else:
            assert current.cell("C1048576").type is ruxcel.CellType.EMPTY
    assert list(_rows_with_heights(data, {})) == [1_048_576]
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        links = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    expected_cells = ["B1048576", "C1048576"] if other_link else ["B1048576"]
    assert [cell.get("r") for cell in xml.findall(".//{*}c")] == expected_cells
    if other_link:
        assert [link.get("ref") for link in xml.findall(".//{*}hyperlink")] == ["C1048576"]
        assert [item.get("Target") for item in links] == ["https://keep.example.com"]
    else:
        assert xml.find("{*}hyperlinks") is None
        assert len(links) == 0


@pytest.mark.parametrize(("kind", "value"), [("d", "2026-12-17"), ("n", "5")])
def test_clear_last_row_protects_neighbor_on_insert(kind: str, value: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    rows = (
        f'<sheetData><row r="1048576"><c r="A1048576" t="{kind}"><v>{value}</v></c>'
        '<c r="B1048576"><v>5</v></c></row></sheetData>'
    )
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<sheetData/>", rows))
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    sheet.range("B1048576:C1048576").clear()
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"worksheet bounds.*Report!1"):
        sheet.insert_rows(1)

    # Assert
    row = _rows_with_heights(workbook.to_bytes(), {})[1_048_576]
    (remaining,) = row.findall("{*}c")
    assert remaining.get("r") == "A1048576"
    assert remaining.get("t") == kind
    assert remaining.findtext("{*}v") == value

    # Act
    sheet.clear()
    workbook.commit()
    sheet.insert_rows(1)

    # Assert
    assert _rows_with_heights(workbook.to_bytes(), {}) == {}


def test_clear_last_row_protects_remaining_hyperlink_until_cleared() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("B1048576", link="https://old.example.com")
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace('ref="B1048576" r:id', 'ref="B1048576:C1048576" r:id'),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    sheet.cell("B1048576").clear()
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"worksheet bounds.*Report!1"):
        sheet.insert_rows(1)

    # Assert
    with ZipFile(BytesIO(workbook.to_bytes())) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert [link.get("ref") for link in xml.findall(".//{*}hyperlink")] == ["C1048576"]

    # Act
    sheet.range("C1048576:D1048576").clear()
    workbook.commit()
    sheet.insert_rows(1)
    output = workbook.to_bytes()

    # Assert
    assert _rows_with_heights(output, {}) == {}
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        links = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    assert xml.find("{*}hyperlinks") is None
    assert len(links) == 0


def test_open_edit_insert_rows_rejects_moving_styled_blank_past_last_row() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1048576", number=7, style=ruxcel.Style(number_format="0.000"))
    blank = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    blank.worksheet("Report").write("A1048576", blank=True)
    edited = ruxcel.Workbook.open_edit_bytes(blank.to_bytes())
    report = edited.worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"worksheet bounds.*Report!1"):
        report.insert_rows(1)
    output = edited.to_bytes()
    assert_package_relationships(output)
    restored = ruxcel.Workbook.open_read_bytes(output)
    for result in report, restored.worksheet("Report"):
        assert result.cell("A1048576").type is ruxcel.CellType.EMPTY
        assert result.cell("A1048576").style.number_format == "0.000"


def test_open_edit_insert_rows_preserves_dependent_formula_across_saves() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=7)
    source.add_worksheet("Other").write("A1", formula=ruxcel.Formula("=Report!A2", 7))
    source.add_worksheet("Independent").write("A1", formula=ruxcel.Formula("=A2+1", 1))
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())

    # Act
    edited.worksheet("Report").insert_rows(2)
    shifted = edited.worksheet("Other").cell("A1").formula
    independent = edited.worksheet("Independent").cell("A1").formula
    outputs = edited.to_bytes(), edited.to_bytes()

    # Assert
    assert shifted.expression == "=Report!A3"
    assert shifted.cached_value == 7
    assert independent.expression == "=A2+1"
    assert independent.cached_value == 1
    for output in outputs:
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            other = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
            third = ElementTree.fromstring(archive.read("xl/worksheets/sheet3.xml"))
            assert other.findtext(".//{*}c[@r='A1']/{*}f") == "Report!A3"
            assert other.findtext(".//{*}c[@r='A1']/{*}v") == "7"
            assert third.findtext(".//{*}c[@r='A1']/{*}f") == "A2+1"
        reopened = ruxcel.Workbook.open_read_bytes(output)
        assert reopened.worksheet("Report").cell("A3").number == 7
        assert reopened.worksheet("Other").cell("A1").formula.expression == "=Report!A3"
        assert reopened.worksheet("Other").cell("A1").formula.cached_value == 7
        assert reopened.worksheet("Independent").cell("A1").formula.expression == "=A2+1"
        assert reopened.worksheet("Independent").cell("A1").formula.cached_value == 1


def test_open_edit_insert_rows_shifts_original_and_edited_formulas_after_commit() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=7)
    other = source.add_worksheet("Other")
    other.write("A1", formula=ruxcel.Formula("=Report!A2", 7))
    other.write("B1", formula="=1")
    data = replace_zip_part(
        source.to_bytes(),
        "xl/worksheets/sheet2.xml",
        lambda xml: xml.replace("<f>Report!A2</f><v>7</v>", "<f>Report!A2</f>"),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)
    report = edited.worksheet("Report")
    dependent = edited.worksheet("Other")
    dependent.write("B1", formula=ruxcel.Formula("=Report!$A$2>0", True))
    edited.commit()

    # Act
    report.insert_rows(2)
    dependent.write("C1", formula=ruxcel.Formula("=Report!A3+1", 8))
    edited.commit()
    report.insert_rows(3)
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    for sheet in dependent, reopened.worksheet("Other"):
        assert sheet.cell("A1").formula.expression == "=Report!A4"
        assert sheet.cell("A1").formula.has_cached_value is False
        assert sheet.cell("B1").formula.expression == "=Report!$A$4>0"
        assert sheet.cell("B1").formula.cached_value is True
        assert sheet.cell("C1").formula.expression == "=Report!A4+1"
        assert sheet.cell("C1").formula.cached_value == 8
    assert reopened.worksheet("Report").cell("A4").number == 7
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert xml.findtext(".//{*}c[@r='A1']/{*}f") == "Report!A4"
        assert xml.find(".//{*}c[@r='A1']/{*}v") is None
        assert xml.findtext(".//{*}c[@r='B1']/{*}f") == "Report!$A$4>0"
        assert xml.findtext(".//{*}c[@r='C1']/{*}f") == "Report!A4+1"


@pytest.mark.parametrize("follower", ['<f t="shared" si="0"/>', '<f t="shared" si="0"></f>'])
def test_open_edit_insert_rows_shifts_only_dependent_shared_formula_follower(follower: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A4", number=7)
    other = source.add_worksheet("Other")
    other.write("A1", formula="=Report!A1")
    other.write("A2", number=42)
    other.write("A4", formula=ruxcel.Formula("=Report!A4", 7))
    data = replace_zip_part(
        source.to_bytes(),
        "xl/worksheets/sheet2.xml",
        lambda xml: xml.replace(
            "<f>Report!A1</f>", '<f t="shared" ref="A1:A4" si="0">Report!A1</f>'
        ).replace("<f>Report!A4</f>", follower),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    original = ruxcel.Workbook.open_read_bytes(data).worksheet("Other")
    edited.worksheet("Report").insert_rows(2)
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    assert original.cell("A4").formula.expression == "=Report!A4"
    for sheet in original, edited.worksheet("Other"), reopened.worksheet("Other"):
        assert sheet.cell("A1").formula.expression == "=Report!A1"
        assert sheet.cell("A2").number == 42
        assert sheet.cell("A3").type is ruxcel.CellType.EMPTY
        assert sheet.cell("A4").formula.cached_value == 7
    assert edited.worksheet("Other").cell("A4").formula.expression == "=Report!A5"
    assert reopened.worksheet("Other").cell("A4").formula.expression == "=Report!A5"
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert xml.find(".//{*}f[@t='shared']") is None
        assert xml.findtext(".//{*}c[@r='A2']/{*}v") == "42"
        assert xml.find(".//{*}c[@r='A2']/{*}f") is None
        assert xml.find(".//{*}c[@r='A3']") is None
        assert xml.findtext(".//{*}c[@r='A4']/{*}f") == "Report!A5"


def test_open_edit_insert_rows_keeps_missing_cache_after_shared_anchor_edit() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=7)
    other = source.add_worksheet("Other")
    other.write("A1", formula=ruxcel.Formula("=Report!A1", 1))
    other.write("A2", formula=ruxcel.Formula("=Report!A2", 7))
    data = replace_zip_part(
        source.to_bytes(),
        "xl/worksheets/sheet2.xml",
        lambda xml: xml.replace(
            "<f>Report!A1</f><v>1</v>", '<f t="shared" ref="A1:A2" si="0">Report!A1</f>'
        ).replace("<f>Report!A2</f><v>7</v>", '<f t="shared" si="0"/>'),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Other").write("A1", number=42)
    edited.commit()
    edited.worksheet("Report").insert_rows(2)
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    for book in edited, reopened:
        sheet = book.worksheet("Other")
        assert sheet.cell("A1").number == 42
        assert sheet.cell("A2").formula.expression == "=Report!A3"
        assert sheet.cell("A2").formula.has_cached_value is False
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert xml.findtext(".//{*}c[@r='A2']/{*}f") == "Report!A3"
        assert xml.find(".//{*}c[@r='A2']/{*}v") is None


def _dependent_array_workbook(tag: str) -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=7)
    other = source.add_worksheet("Other")
    other.write("A1", formula="=Report!A2:A3")
    other.write("A2", number=0)
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    array = f"<{tag} xmlns:m='{namespace}' ref='A1:A2' t='array' ca='1'>Report!A2:A3</{tag}>"
    data = replace_zip_part(
        source.to_bytes(),
        "xl/worksheets/sheet2.xml",
        lambda xml: xml.replace("<f>Report!A2:A3</f>", array),
    )
    return ruxcel.Workbook.open_edit_bytes(data)


@pytest.mark.parametrize("tag", ["f", "m:f"])
def test_open_edit_insert_rows_preserves_dependent_array_formula(tag: str) -> None:
    # Arrange
    edited = _dependent_array_workbook(tag)

    # Act
    edited.worksheet("Report").insert_rows(2)
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(output)

    # Assert
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        part = archive.read("xl/worksheets/sheet2.xml")
        xml = ElementTree.fromstring(part)
        assert f"<{tag} ".encode() in part
        assert xml.findtext(".//{*}f[@t='array'][@ref='A1:A2'][@ca='1']") == "Report!A3:A4"
    assert reopened.worksheet("Other").cell("A1").formula.expression == "=Report!A3:A4"
    with pytest.raises(ValueError, match=r"array formula"):
        reopened.worksheet("Other").write("A2", number=1)


@pytest.mark.parametrize("tag", ["f", "m:f"])
def test_open_edit_insert_rows_updates_prefixed_dependent_cell_once(tag: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=7)
    source.add_worksheet("Other").write("A1", formula=ruxcel.Formula("=Report!A2", 7))
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    data = replace_zip_part(
        source.to_bytes(),
        "xl/worksheets/sheet2.xml",
        lambda xml: (
            xml.replace('<c r="A1">', f'<m:c xmlns:m="{namespace}" r="A1">')
            .replace("</c>", "</m:c>")
            .replace("<f>Report!A2</f>", f"<{tag}>Report!A2</{tag}>")
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Report").insert_rows(2)
    output = edited.to_bytes()
    edited.commit()
    edited.worksheet("Other").insert_rows(1)
    moved = edited.to_bytes()

    # Assert
    assert edited.worksheet("Other").cell("A2").formula.expression == "=Report!A3"
    for result, address in (output, "A1"), (moved, "A2"):
        assert_package_relationships(result)
        with ZipFile(BytesIO(result)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
            (cell,) = xml.findall(".//{*}c")
            assert cell.attrib["r"] == address
            assert cell.tag == f"{{{namespace}}}c"
            assert cell.findtext(f"{{{namespace}}}f") == "Report!A3"
            assert cell.findtext(f"{{{namespace}}}v") == "7"
        reopened = ruxcel.Workbook.open_read_bytes(result)
        assert reopened.worksheet("Other").cell(address).formula.expression == "=Report!A3"
        assert reopened.worksheet("Other").cell(address).formula.cached_value == 7


def test_open_edit_insert_rows_keeps_namespace_on_fully_prefixed_sheet() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=7)
    source.add_worksheet("Other")
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    data = replace_zip_part(
        source.to_bytes(),
        "xl/worksheets/sheet2.xml",
        lambda _: (
            f'<m:worksheet xmlns:m="{namespace}"><m:sheetData><m:row r="1">'
            '<m:c r="A1"><m:f>Report!A2</m:f><m:v>7</m:v></m:c>'
            '<m:c r="B1"><m:v>1</m:v></m:c>'
            "</m:row></m:sheetData></m:worksheet>"
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Report").insert_rows(2)
    edited.worksheet("Other").write("B1", text="updated")
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Other")

    # Assert
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        namespaces = {"m": namespace}
        row = xml.find("m:sheetData/m:row", namespaces)
        assert row is not None
        assert [cell.tag for cell in row] == [f"{{{namespace}}}c", f"{{{namespace}}}c"]
        assert row.findtext("m:c[@r='A1']/m:f", namespaces=namespaces) == "Report!A3"
        assert row.findtext("m:c[@r='A1']/m:v", namespaces=namespaces) == "7"
        assert row.findtext("m:c[@r='B1']/m:is/m:t", namespaces=namespaces) == "updated"
    assert reopened.cell("A1").formula.expression == "=Report!A3"
    assert reopened.cell("A1").formula.cached_value == 7
    assert reopened.cell("B1").value == "updated"


def test_open_edit_insert_rows_preserves_quoted_hyperlink_attributes() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", text="Details")
    source.add_worksheet("Other").write("A1", number=7)
    links = (
        '<hyperlinks><hyperlink ref="A2" location="Other!A1" '
        """tooltip='Say "yes"' display="A &amp; B&#xA;&quot;C&quot;"/></hyperlinks>"""
    )
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("</sheetData>", f"</sheetData>{links}"),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Report").insert_rows(2)
    output = edited.to_bytes()

    # Assert
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        (link,) = xml.findall(".//{*}hyperlink")
        assert link.attrib["ref"] == "A3"
        assert link.attrib["location"] == "Other!A1"
        assert link.attrib["tooltip"] == 'Say "yes"'
        assert link.attrib["display"] == 'A & B\n"C"'
    reopened = ruxcel.Workbook.open_read_bytes(output)
    assert reopened.worksheet("Report").cell("A3").link.url == "Other!A1"


def test_open_edit_insert_rows_rejection_keeps_previous_formula_changes() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A2", number=7)
    source.add_worksheet("Other").write("A1", formula="=Report!A2")
    source.add_worksheet("Limit").write("A1", formula="=Report!A1048575")
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")
    report.insert_rows(2)
    edited.worksheet("Other").write("B1", formula="=Report!A3+1")
    edited.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"insert_rows.*Report!2"):
        report.insert_rows(2)

    output = edited.to_bytes()
    for book in edited, ruxcel.Workbook.open_read_bytes(output):
        assert book.worksheet("Report").cell("A3").number == 7
        assert book.worksheet("Other").cell("A1").formula.expression == "=Report!A3"
        assert book.worksheet("Other").cell("B1").formula.expression == "=Report!A3+1"
        assert book.worksheet("Limit").cell("A1").formula.expression == "=Report!A1048576"
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert xml.findtext(".//{*}c[@r='A1']/{*}f") == "Report!A3"
        assert xml.findtext(".//{*}c[@r='B1']/{*}f") == "Report!A3+1"


def test_open_edit_insert_rows_updates_ooxml() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", text="header")
    worksheet.write("A2", number=1)
    worksheet.write("A3", formula="=A2")
    worksheet.write("B3", link="https://example.com")
    worksheet.write_matrix(
        "C3",
        [["Item"], ["first"]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items"),
    )
    worksheet.set_row_height(3, 30)

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    edited.worksheet("Report").insert_rows(2)
    reopened = ruxcel.Workbook.open_read_bytes(edited.to_bytes()).worksheet("Report")

    # Assert
    assert reopened.cell("A1").value == "header"
    assert reopened.cell("A2").type is ruxcel.CellType.EMPTY
    assert reopened.cell("A3").number == 1
    assert reopened.cell("A4").formula.expression == "=A3"
    assert reopened.cell("B4").link.url == "https://example.com"
    assert reopened.row_height(4) == 30
    assert reopened.table("Items").top_left.value == "Item"


@pytest.mark.parametrize(
    "formula",
    [
        "=Data!A1048576",
        "=SUM(Data!A1:$B$1048576)",
        "=SUM(Data!$B$0:B4)",
        "=SUM(Report!A1:$B$1048577)",
        "=SUM(A1:$B$0)",
        "=SUM(Data!1:7)",
        "=SUM(Data!$A:$B)",
        "=SUM($4:$4)",
        "=SUM(A:B)",
        "=[source.xlsx]Data!A2",
        "='[source.xlsx]Data'!A2",
        "=Data:Report!A2",
        "='Data:Report'!A2",
        "=SUM('Data'!$A$2:'Report'!$B$4)",
        "=R2C1+A2",
        "=R2C[-1]+A2",
        "=RC[-1]+A2",
        '=INDIRECT("Data!A2")',
        '=indirect ("Data!A2")',
        '=_xlfn.INDIRECT("Data!A2")',
        "=Data!A2#",
        "=SUM(A2:)",
        "=SUM(Items[Q2)",
    ],
)
def test_insert_rows_rejects_unsafe_formula_without_changes(formula: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    data = workbook.add_worksheet("Data")
    report = workbook.add_worksheet("Report")
    data.write("A2", number=42)
    data.write("B2", formula="=A2")
    report.write("A1", formula=formula)
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"insert_rows.*Data!2"):
        data.insert_rows(2)

    assert data.cell("A2").number == 42
    assert data.cell("B2").formula.expression == "=A2"
    assert report.cell("A1").formula.expression == formula
    output = workbook.to_bytes()
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        source = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        dependent = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        assert source.findtext(".//{*}c[@r='B2']/{*}f") == "A2"
        assert dependent.findtext(".//{*}c[@r='A1']/{*}f") == formula[1:]
    reopened = ruxcel.Workbook.open_read_bytes(output)
    assert reopened.worksheet("Data").cell("A2").number == 42
    assert reopened.worksheet("Data").cell("B2").formula.expression == "=A2"
    assert reopened.worksheet("Report").cell("A1").formula.expression == formula


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("row", [2, 3])
def test_insert_rows_inside_table_preserves_data_and_dependent_formula(
    opened: bool, row: int
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Data").write_matrix(
        "A1",
        [["Amount"], [10], [20]],
        table=ruxcel.TableSpec(name="Sales", header_first_row=True),
    )
    workbook.add_worksheet("Summary").write("A1", formula="=SUM(Data!$A$2:A3)")
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Data")
    handle = sheet.table("Sales")

    # Act / Assert
    with pytest.raises(ValueError, match=r"insert_rows.*Excel Table"):
        sheet.insert_rows(row, count=2)

    assert handle.spec.range == "A1:A3"
    saved = workbook.to_bytes()
    assert_package_relationships(saved)
    for book in workbook, ruxcel.Workbook.open_read_bytes(saved):
        data = book.worksheet("Data")
        assert data.table("Sales").spec.range == "A1:A3"
        assert data.cell("A2").number == 10
        assert data.cell("A3").number == 20
        assert book.worksheet("Summary").cell("A1").formula.expression == "=SUM(Data!$A$2:A3)"
    with ZipFile(BytesIO(saved)) as archive:
        table = ElementTree.fromstring(archive.read("xl/tables/table1.xml"))
        assert table.get("ref") == "A1:A3"


def test_insert_rows_reports_invalid_position() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    data = workbook.add_worksheet("Data")

    # Act / Assert
    with pytest.raises(ValueError, match=r"insert_rows.*Data!1048577"):
        data.insert_rows(1_048_577)


def _workbook_with_frozen_rows(opened: bool, rows: int, columns: int) -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="Keep")
    report.write("A2", number=7)
    report.write("B4", text="Tail")
    report.freeze_panes(rows, columns)
    other = workbook.add_worksheet("Other")
    other.write("A1", formula="=Report!A2")
    other.freeze_panes(1_048_575, 0)
    workbook.commit()
    return ruxcel.Workbook.open_edit_bytes(workbook.to_bytes()) if opened else workbook


def _assert_rejected_pane_shift(
    workbook: ruxcel.Workbook | ruxcel.ReadWorkbook, frozen_rows: int
) -> None:
    report = workbook.worksheet("Report")
    assert report.frozen_panes() == (frozen_rows, 0)
    assert report.cell("A1").value == "Keep"
    assert report.cell("A2").number == 7
    assert report.cell("B4").value == "Tail"
    assert report.tables() == []
    assert workbook.worksheet("Other").frozen_panes() == (1_048_575, 0)
    assert workbook.worksheet("Other").cell("A1").formula.expression == "=Report!A2"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize(
    ("frozen_rows", "insertion"),
    [(1_048_575, 1), (1_048_574, 2), (1_048_575, 2), (1_048_575, "table-header")],
    ids=["one-row", "two-rows", "past-end", "table-header"],
)
def test_insert_rows_rejects_freeze_panes_overflow(
    opened: bool, frozen_rows: int, insertion: int | Literal["table-header"]
) -> None:
    # Arrange
    workbook = _workbook_with_frozen_rows(opened, frozen_rows, 0)
    report = workbook.worksheet("Report")

    # Act / Assert
    if insertion == "table-header":
        with pytest.raises(ValueError, match=r"^add_table: .*Report!A2:A2.*bounds"):
            report.add_table("A2:A2", ruxcel.TableSpec(headers=["Count"]))
    else:
        with pytest.raises(ValueError, match=r"^insert_rows: .*bounds.*Report!2\b"):
            report.insert_rows(2, count=insertion)

    # Assert
    _assert_rejected_pane_shift(workbook, frozen_rows)
    workbook.commit()
    _assert_rejected_pane_shift(workbook, frozen_rows)
    saved = workbook.to_bytes()
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        source = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        dependent = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        (pane,) = source.findall("{*}sheetViews/{*}sheetView/{*}pane")
        assert pane.get("ySplit") == str(frozen_rows)
        assert source.findtext(".//{*}c[@r='A2']/{*}v") == "7"
        assert dependent.findtext(".//{*}c[@r='A1']/{*}f") == "Report!A2"
    _assert_rejected_pane_shift(ruxcel.Workbook.open_read_bytes(saved), frozen_rows)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize(
    ("frozen_rows", "row", "insertion", "expected_rows", "tail"),
    [
        pytest.param(1_048_573, 2, 2, 1_048_575, "B6", id="last-visible-row"),
        pytest.param(2, 4, 2, 2, "B6", id="below-pane"),
        pytest.param(1_048_574, 2, "table-header", 1_048_575, "B5", id="table-header"),
    ],
)
def test_insert_rows_preserves_valid_freeze_panes(
    opened: bool,
    frozen_rows: int,
    row: int,
    insertion: int | Literal["table-header"],
    expected_rows: int,
    tail: str,
) -> None:
    # Arrange
    workbook = _workbook_with_frozen_rows(opened, frozen_rows, 1)
    report = workbook.worksheet("Report")

    # Act
    if insertion == "table-header":
        report.add_table("A2:A2", ruxcel.TableSpec(headers=["Count"]))
    else:
        report.insert_rows(row, count=insertion)
    immediate = report.frozen_panes()
    workbook.commit()
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    assert immediate == report.frozen_panes() == (expected_rows, 1)
    assert reopened.worksheet("Report").frozen_panes() == (expected_rows, 1)
    assert reopened.worksheet("Report").cell(tail).value == "Tail"
    assert reopened.worksheet("Other").frozen_panes() == (1_048_575, 0)
    assert_package_relationships(saved)
    (pane,) = _sheet_views(saved).findall("{*}sheetView/{*}pane")
    assert pane.get("ySplit") == str(expected_rows)
    assert pane.get("xSplit") == "1"
    assert pane.get("topLeftCell") == f"B{expected_rows + 1}"


def _workbook_with_table_totals(opened: bool) -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "B2",
        [["Name", "Sum"], ["X", 5]],
        table=ruxcel.TableSpec(name="Items", header_first_row=True, totals={"Sum": "sum"}),
    )
    sheet.write("A3", text="neighbor")
    workbook.commit()
    return ruxcel.Workbook.open_edit_bytes(workbook.to_bytes()) if opened else workbook


@pytest.mark.parametrize(
    ("operation", "expected"),
    [
        ("write", "write: Report!B2: cannot write to a non-anchor merged cell"),
        ("write_column", "write_column: Report!C1048576: range exceeds worksheet bounds"),
    ],
    ids=["merged_cell", "column_overflow"],
)
def test_write_reports_operation_and_address_once(operation: str, expected: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.merge("A2:B2")

    # Act
    if operation == "write":
        with pytest.raises(ValueError, match=r"Report!") as error:
            sheet.write("B2", number=1)
    else:
        with pytest.raises(ValueError, match=r"Report!") as error:
            sheet.write_column("C1048576", [1, 2])

    # Assert
    assert str(error.value) == expected


_INVALID_COORDINATES: list[tuple[Callable[[ruxcel.Worksheet], object], str]] = [
    (lambda ws: ws.write("XFE1", number=1), "write: Data!XFE1: invalid address"),
    (lambda ws: ws.cell("A0"), "cell: Data!A0: invalid address"),
    (lambda ws: ws.cell("a1"), "cell: Data!a1: invalid address"),
    (lambda ws: ws.cell("$A$1"), "cell: Data!$A$1: invalid address"),
    (
        lambda ws: ws.set_named_style("A1:B1", "header"),
        "set_named_style: Data!A1:B1: invalid address",
    ),
    (lambda ws: ws.write_row("A0", [1]), "write_row: Data!A0: invalid address"),
    (
        lambda ws: ws.write_column("A1048577", [1]),
        "write_column: Data!A1048577: invalid address",
    ),
    (
        lambda ws: ws.write_matrix("A1:B1", [[1]]),
        "write_matrix: Data!A1:B1: invalid address",
    ),
    (
        lambda ws: ws.write_dataframe("XFE1", pytest.importorskip("pyarrow").table({"x": [1]})),
        "write_dataframe: Data!XFE1: invalid address",
    ),
    (lambda ws: ws.range("A1:A0"), "range: Data!A1:A0: invalid range"),
    (lambda ws: ws.range("A1"), "range: Data!A1: invalid range"),
    (lambda ws: ws.fill_range("A1:A0", 2), "fill_range: Data!A1:A0: invalid range"),
    (lambda ws: ws.merge("A0:B1"), "merge: Data!A0:B1: invalid range"),
    (lambda ws: ws.unmerge("B1:A1"), "unmerge: Data!B1:A1: invalid range"),
    (lambda ws: ws.merge("A1:A1"), "merge: Data!A1:A1: range must contain multiple cells"),
    (lambda ws: ws.unmerge("A1:A1"), "unmerge: Data!A1:A1: range is not merged"),
    (
        lambda ws: ws.add_table("A1:B1:C1", ruxcel.TableSpec(header_first_row=True)),
        "add_table: Data!A1:B1:C1: invalid range",
    ),
    (
        lambda ws: ws.write_matrix("A1", [[1], [2, 3]]),
        "write_matrix: Data!A1: matrix must be rectangular",
    ),
    (
        lambda ws: ws.write_matrix("A1", [], table=ruxcel.TableSpec(headers=["Value"])),
        "write_matrix: Data!A1: table data must not be empty",
    ),
    (
        lambda ws: ws.write_dataframe("A1", pytest.importorskip("pyarrow").table({})),
        "write_dataframe: Data!A1: dataframe must have at least one column",
    ),
    (
        lambda ws: ws.write_row("XFD1", [1, 2]),
        "write_row: Data!XFD1: range exceeds worksheet bounds",
    ),
    (
        lambda ws: ws.write_column("A1048576", [1, 2]),
        "write_column: Data!A1048576: range exceeds worksheet bounds",
    ),
    (
        lambda ws: ws.write_matrix("XFD1", [[1, 2]]),
        "write_matrix: Data!XFD1: range exceeds worksheet bounds",
    ),
    (
        lambda ws: ws.write_dataframe("A1048576", pytest.importorskip("pyarrow").table({"x": [1]})),
        "write_dataframe: Data!A1048576: range exceeds worksheet bounds",
    ),
    (
        lambda ws: ws.fill_range("A1:A1000001", 1),
        "fill_range: Data!A1:A1000001: range exceeds 1000000-cell limit",
    ),
]
_BUFFER_CASE: tuple[Callable[[ruxcel.Worksheet], object], str] = (
    lambda ws: ws.write_matrix("A1", memoryview(b"12")),
    "write_matrix: Data!A1: buffer must be two-dimensional C-contiguous native-endian bool, integer, float32, or float64",
)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("invoke", "expected"),
    [
        *_INVALID_COORDINATES,
        pytest.param(*_BUFFER_CASE, id="one-dimensional-buffer"),
    ],
)
def test_worksheet_reports_invalid_coordinates(
    opened: bool,
    invoke: Callable[[ruxcel.Worksheet], ruxcel.Cell | ruxcel.Range | ruxcel.ExcelTable | None],
    expected: str,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Data")
    sheet.write("C3", number=30)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Data")
    sheet.write_row("A1", [10, 20])
    addresses = ("A1", "B1", "C3")

    # Act
    with pytest.raises(ValueError, match=r"Data!") as error:
        invoke(sheet)
    pending = [sheet.cell(address).number for address in addresses]
    workbook.commit()
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Data")
    with ZipFile(BytesIO(saved)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    cells = [(cell.attrib["r"], cell.findtext("{*}v")) for cell in xml.iterfind(".//{*}c")]

    # Assert
    assert str(error.value) == expected
    assert pending == [10, 20, 30]
    assert [reopened.cell(address).number for address in addresses] == [10, 20, 30]
    assert_package_relationships(saved)
    assert cells == [("A1", "10"), ("B1", "20"), ("C3", "30")]
    assert xml.find("{*}mergeCells") is None
    assert xml.find("{*}tableParts") is None


class _NonStringAddress:
    @override
    def __str__(self) -> str:
        raise AssertionError("unexpected address conversion")

    @override
    def __repr__(self) -> str:
        raise AssertionError("unexpected address representation")


_ADDRESS_OPERATIONS: list[tuple[Callable[[ruxcel.Worksheet, str], object], str]] = [
    (lambda ws, arg: ws.cell(arg), "cell: address"),
    (lambda ws, arg: ws.range(arg), "range: address"),
    (lambda ws, arg: ws.write(arg, number=1), "write: address"),
    (lambda ws, arg: ws.set_named_style(arg, "header"), "set_named_style: address"),
    (lambda ws, arg: ws.fill_range(arg, 1), "fill_range: address"),
    (lambda ws, arg: ws.merge(arg), "merge: range"),
    (lambda ws, arg: ws.unmerge(arg), "unmerge: range"),
    (
        lambda ws, arg: ws.add_table(arg, ruxcel.TableSpec(header_first_row=True)),
        "add_table: range",
    ),
    (lambda ws, arg: ws.write_row(arg, [1]), "write_row: address"),
    (lambda ws, arg: ws.write_column(arg, [1]), "write_column: address"),
    (lambda ws, arg: ws.write_matrix(arg, [[1]]), "write_matrix: address"),
    (
        lambda ws, arg: ws.write_dataframe(arg, pytest.importorskip("pyarrow").table({"x": [1]})),
        "write_dataframe: address",
    ),
]


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("invoke", "context"),
    _ADDRESS_OPERATIONS,
)
def test_worksheet_reports_non_string_coordinates(
    opened: bool,
    invoke: Callable[
        [ruxcel.Worksheet, str],
        ruxcel.Cell | ruxcel.Range | ruxcel.ExcelTable | None,
    ],
    context: str,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Data 1")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Data 1")
    sheet.write_row("A1", [10, 20])
    invalid = _NonStringAddress()

    # Act
    with pytest.raises(TypeError) as error:
        invoke(sheet, invalid)  # type: ignore[arg-type]  # exercise non-string addresses
    pending = sheet.cell("A1").number, sheet.cell("B1").number
    workbook.commit()
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Data 1")

    # Assert
    assert str(error.value) == f"{context} must be a string (Data 1)"
    assert pending == (10, 20)
    assert (reopened.cell("A1").number, reopened.cell("B1").number) == (10, 20)


def test_worksheet_uses_original_coordinates_from_str_subclass() -> None:
    # Arrange
    class Address(str):
        @override
        def __str__(self) -> str:
            return "Z9"

    sheet = ruxcel.Workbook.new().add_worksheet("Report")

    # Act
    sheet.write(Address("A1"), number=7)
    sheet.fill_range(Address("B1:C1"), 8)
    with pytest.raises(ValueError, match=r"invalid address") as error:
        sheet.cell(Address("a1"))

    # Assert
    assert str(error.value) == "cell: Report!a1: invalid address"
    assert [sheet.cell(address).number for address in ("A1", "B1", "C1")] == [7, 8, 8]
    assert sheet.cell("Z9").type is ruxcel.CellType.EMPTY


def open_table_without_header_row() -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_matrix(
        "A1", [[5], [6], [7]], table=ruxcel.TableSpec(name="Items", headers=["Value"])
    )
    sheet.cell("A2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    data = replace_zip_part(
        source.to_bytes(),
        "xl/tables/table1.xml",
        lambda xml: xml.replace('<autoFilter ref="A1:A4"/>', "").replace(
            'ref="A1:A4"', 'ref="A2:A4" headerRowCount="0"'
        ),
    )
    return ruxcel.Workbook.open_edit_bytes(data)


def assert_no_header_or_filter(parts: dict[str, bytes]) -> ElementTree.Element:
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.get("headerRowCount") == "0"
    assert definition.find("{*}autoFilter") is None
    return definition


@pytest.mark.parametrize(
    ("operation", "expected"),
    [("write", ["100", "6", "7"]), ("cell", ["", "6", "7"]), ("range", ["", "", "7"])],
    ids=["write", "clear_cell", "clear_range"],
)
def test_table_without_header_row_accepts_body_edits(operation: str, expected: list[str]) -> None:
    # Arrange
    workbook = open_table_without_header_row()
    sheet = workbook.worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match="boundary"):
        sheet.range("A1:A2").clear()

    # Act
    if operation == "write":
        sheet.write("A2", number=100)
    elif operation == "cell":
        sheet.cell("A2").clear()
    else:
        sheet.range("A2:A3").clear()
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.cell("A1").value == "Value"
        assert [current.cell(f"A{row}").value for row in (2, 3, 4)] == expected
        assert current.table("Items").spec.headers == ["Value"]
    assert_no_header_or_filter(table_parts(saved))


@pytest.mark.parametrize("target", ["A2:A4", "B2:B4"], ids=["rename", "move"])
def test_apply_spec_preserves_table_without_header_row(target: str) -> None:
    # Arrange
    workbook = open_table_without_header_row()
    sheet = workbook.worksheet("Report")
    sheet.write("B3", number=8)
    table = sheet.table("Items")
    spec = table.spec
    spec.range = target
    spec.headers = ["Units"]
    spec.style = "TableStyleDark2"

    # Act
    table.apply_spec(spec)
    pending = table.top_left.value
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert pending == ("5" if target == "A2:A4" else "")
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Items").spec.range == target
        assert current.table("Items").spec.headers == ["Units"]
        assert current.table("Items").spec.style == "TableStyleDark2"
        assert current.cell("A2").number == 5
        assert current.cell("B2").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").number == 8
    parts = table_parts(saved)
    assert table_parts(workbook.to_bytes()) == parts
    definition = assert_no_header_or_filter(parts)
    assert definition.get("ref") == target
    assert definition.find(".//{*}tableColumn[@name='Units']") is not None


def _cell_font(cell: ruxcel.Cell) -> ruxcel.Font:
    font = cell.style.font
    assert font is not None
    return font


def test_sort_table_without_header_row_includes_first_value_and_style() -> None:
    # Arrange
    workbook = open_table_without_header_row()
    sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    spec = table.spec
    spec.sort_by = [ruxcel.SortKey("Value", descending=True)]
    spec.column_formats = {"Value": "0.000"}

    # Act
    table.apply_spec(spec)
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        cells = [current.cell(f"A{row}") for row in (2, 3, 4)]
        assert [cell.number for cell in cells] == [7, 6, 5]
        assert [_cell_font(cell).bold for cell in cells] == [False, False, True]
        assert all(cell.style.number_format == "0.000" for cell in cells)
    parts = table_parts(saved)
    worksheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert worksheet.findtext(".//{*}c[@r='A2']/{*}v") == "7"
    assert_no_header_or_filter(parts)


def test_table_without_header_row_includes_first_value_in_totals() -> None:
    # Arrange
    workbook = open_table_without_header_row()
    sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    spec = table.spec
    spec.headers = ["Qty\rUSD"]
    spec.totals = {"Qty\rUSD": "sum"}

    # Act
    table.apply_spec(spec)
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match="totals row"):
        sheet.write("A5", number=10)

    # Act
    saved = workbook.to_bytes()

    # Assert
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.cell("A2").number == 5
        assert current.cell("A5").formula.expression == "=SUBTOTAL(109,A2:A4)"
    parts = table_parts(saved)
    definition = assert_no_header_or_filter(parts)
    assert definition.get("totalsRowCount") == "1"
    xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert xml.findtext(".//{*}c[@r='A5']/{*}f") == "SUBTOTAL(109,A2:A4)"


def _assert_items_header_and_totals(sheet: ruxcel.Worksheet, address: str) -> None:
    assert sheet.cell("C2").value == "Sum"
    assert sheet.cell("C4").formula.expression == "=SUBTOTAL(109,[Sum])"
    assert not sheet.cell("C4").formula.has_cached_value
    assert sheet.cell("B4").type is ruxcel.CellType.EMPTY
    assert sheet.cell(address).style.number_format == "0.000"
    assert sheet.table("Items").spec.headers == ["Name", "Sum"]
    assert sheet.table("Items").spec.totals == {"Sum": "sum"}


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("address", ["C2", "C4", "B4"], ids=["header", "total", "empty_total"])
def test_write_rejects_table_header_and_totals(opened: bool, address: str) -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened)
    sheet = workbook.worksheet("Report")
    sheet.range("B2:C4").set_style(ruxcel.Style(number_format="0.000"))
    before = table_parts(workbook.to_bytes())

    # Act / Assert
    if address == "C4":
        with pytest.raises(ValueError, match=rf"write: Report!{address}.*Table"):
            sheet.write(address, formula=ruxcel.Formula('="foo"', "foo"))
    else:
        with pytest.raises(ValueError, match=rf"write: Report!{address}.*Table"):
            sheet.write(address, text="Other", style=ruxcel.Style.default())

    # Assert
    _assert_items_header_and_totals(sheet, address)

    # Act
    workbook.commit()
    saved = workbook.to_bytes()
    repeated = workbook.to_bytes()

    # Assert
    _assert_items_header_and_totals(sheet, address)
    restored = ruxcel.Workbook.open_read_bytes(repeated).worksheet("Report")
    _assert_items_header_and_totals(restored, address)
    parts = table_parts(saved)
    assert parts == table_parts(repeated) == before
    xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert xml.findtext(".//{*}c[@r='C4']/{*}f") == "SUBTOTAL(109,[Sum])"
    assert xml.find(".//{*}c[@r='C4']/{*}v") is None
    table = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert table.find(".//{*}tableColumn[@name='Sum'][@totalsRowFunction='sum']") is not None


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("operation", "address"),
    [
        ("write_row", "A2"),
        ("write_column", "C3"),
        ("write_matrix", "A3"),
        ("write_dataframe", "A2"),
        ("fill_range", "A2:C3"),
        ("Range.fill", "A3:C4"),
    ],
)
def test_batch_rejects_table_header_and_totals(opened: bool, operation: str, address: str) -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened)
    sheet = workbook.worksheet("Report")
    sheet.write_column("A2", ["top", "middle", "bottom"])
    before = table_parts(workbook.to_bytes())

    # Act / Assert
    if operation == "write_row":
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}.*Table"):
            sheet.write_row(address, [1, 2])
    elif operation == "write_column":
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}.*Table"):
            sheet.write_column(address, [1, 2])
    elif operation == "write_matrix":
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}.*Table"):
            sheet.write_matrix(address, [[1, 2], [3, 4]])
    elif operation == "write_dataframe":
        pyarrow = pytest.importorskip("pyarrow")
        frame = pyarrow.table({"Code": [1], "Price": [2]})
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}.*Table"):
            sheet.write_dataframe(address, frame)
    elif operation == "fill_range":
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}.*Table"):
            sheet.fill_range(address, 1)
    else:
        with pytest.raises(ValueError, match=rf"{operation}: Report!{address}.*Table"):
            sheet.range(address).fill(1)

    # Assert
    assert [sheet.cell(f"A{row}").value for row in (2, 3, 4)] == ["top", "middle", "bottom"]
    assert sheet.cell("B2").value == "Name"
    assert sheet.cell("B3").value == "X"
    assert sheet.cell("C3").number == 5
    assert sheet.cell("B4").type is ruxcel.CellType.EMPTY
    assert sheet.cell("C4").formula.expression == "=SUBTOTAL(109,[Sum])"

    # Act
    workbook.commit()

    # Assert
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_formula_fill_rejects_table_header_and_totals_atomically(opened: bool) -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened)
    sheet = workbook.worksheet("Report")
    sheet.fill_range("A2:A4", value=ruxcel.Formula("=1", "original"))
    before = table_parts(workbook.to_bytes())
    replacement = ruxcel.Formula("=2", 2)

    # Act / Assert
    with pytest.raises(ValueError, match="Table header or totals"):
        sheet.fill_range("A2:C3", value=replacement)
    with pytest.raises(ValueError, match="Table header or totals"):
        sheet.range("A3:C4").fill(replacement)

    # Assert
    for address in ("A2", "A3", "A4"):
        assert sheet.cell(address).formula.cached_value == "original"

    # Act
    workbook.commit()

    # Assert
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_empty_batch_preserves_table_header_and_totals(opened: bool) -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened)
    sheet = workbook.worksheet("Report")
    before = table_parts(workbook.to_bytes())

    # Act
    sheet.write_row("B2", [])
    sheet.write_column("C4", [])
    sheet.write_matrix("C3", [[], []])
    workbook.commit()

    # Assert
    assert table_parts(workbook.to_bytes()) == before

    # Act / Assert
    with pytest.raises(ValueError, match="worksheet bounds"):
        sheet.write_matrix("B1048576", [[], []])


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_write_table_body_and_released_totals(opened: bool) -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    spec = table.spec
    spec.headers = ["Code", "Price"]
    spec.totals = None

    # Act
    sheet.cell("C2").patch_style(ruxcel.Style(number_format="0.000"))
    sheet.write("C3", formula=ruxcel.Formula("=3+4", 7))
    table.apply_spec(spec)
    sheet.write_row("A3", ["outside", "Y"])
    sheet.fill_range("B4:C4", 8)
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert_package_relationships(saved)
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Items").spec.range == "B2:C3"
        assert current.table("Items").spec.totals is None
        assert current.cell("C2").value == "Price"
        assert current.cell("C2").style.number_format == "0.000"
        assert current.cell("A3").value == "outside"
        assert current.cell("B3").value == "Y"
        assert current.cell("C3").formula.expression == "=3+4"
        assert current.cell("C3").formula.cached_value == 7
        assert current.cell("B4").number == current.cell("C4").number == 8


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("address", ["B2", "B4", "C4", "C2:C3", "B4:B4", "C3:C4", "A3:B3", "C3:D3"])
def test_clear_rejects_table_header_totals_and_crossing_body(opened: bool, address: str) -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened)
    sheet = workbook.worksheet("Report")
    sheet.range("B4:C4").set_style(ruxcel.Style(number_format="0.000"))
    target = sheet.range(address) if ":" in address else sheet.cell(address)

    # Act / Assert
    with pytest.raises(ValueError, match=rf"clear.*Table.*Report!{address}"):
        target.clear()

    # Assert
    data = workbook.to_bytes()
    assert_package_relationships(data)
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    for current in sheet, restored:
        assert current.table("Items").spec.range == "B2:C4"
        assert current.cell("A3").value == "neighbor"
        assert current.cell("B2").value == "Name"
        assert current.cell("C2").value == "Sum"
        assert current.cell("B3").value == "X"
        assert current.cell("C3").number == 5
        assert current.cell("B4").style.number_format == "0.000"
        assert current.cell("C4").style.number_format == "0.000"
    assert restored.cell("C4").formula.expression == "=SUBTOTAL(109,[Sum])"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_clear_beside_table_and_inside_body_preserves_table(opened: bool) -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.range("A2:A4").clear()
    sheet.range("C3:C3").clear()
    sheet.cell("B3").clear()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    for current in sheet, restored:
        assert current.table("Items").spec.range == "B2:C4"
        assert current.table("Items").spec.totals == {"Sum": "sum"}
        assert current.cell("B2").value == "Name"
        assert current.cell("C2").value == "Sum"
        for address in ("A3", "B3", "C3"):
            assert current.cell(address).type is ruxcel.CellType.EMPTY
    assert restored.cell("C4").formula.expression == "=SUBTOTAL(109,[Sum])"


def test_excel_table_round_trip() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    table = worksheet.write_matrix(
        "A1",
        [["Item", "Amount"], ["Books", 3]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales", style="TableStyleMedium4"),
    )
    result = workbook.to_bytes()
    repeated = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(repeated).worksheet("Report")

    # Assert
    assert table.name == "Sales"
    assert table.top_left.value == "Item"
    assert_package_relationships(result)
    with ZipFile(BytesIO(result)) as archive:
        assert "xl/tables/table1.xml" in archive.namelist()
        table_xml = archive.read("xl/tables/table1.xml")
    assert b'name="TableStyleMedium4"' in table_xml
    definition = ElementTree.fromstring(table_xml)
    assert definition.attrib["ref"] == "A1:B2"
    assert definition.get("totalsRowShown") == "0"
    assert definition.get("totalsRowCount", "0") == "0"
    assert b"totalsRowFunction" not in table_xml
    spec = restored.table("Sales").spec
    assert spec.headers == ["Item", "Amount"]
    assert spec.style == "TableStyleMedium4"
    assert spec.totals is None
    assert spec.range == "A1:B2"
    assert restored.cell("A2").value == "Books"
    assert restored.cell("B2").number == 3
    assert [table.name for table in restored.tables()] == ["Sales"]

    # Arrange
    existing = ruxcel.Workbook.new()
    sheet = existing.add_worksheet("Existing")
    sheet.write_matrix("A1", [["Name", "Count"], ["Ada", 1]])

    # Act
    assert (
        sheet.add_table("A1:B2", ruxcel.TableSpec(header_first_row=True, name="People")).name
        == "People"
    )

    # Assert
    with pytest.raises(ValueError, match=r"mutually exclusive"):
        ruxcel.TableSpec(headers=["Name"], header_first_row=True)


def test_excel_table_apply_spec_removes_style_and_totals() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    table = sheet.write_matrix(
        "B2",
        [["Units"], [42]],
        table=ruxcel.TableSpec(
            header_first_row=True,
            style="TableStyleLight21",
            totals={"Units": "max"},
        ),
    )
    spec = table.spec
    spec.style = None
    spec.totals = None

    # Act
    table.apply_spec(spec)
    workbook.commit()
    result = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

    # Assert
    assert table.spec.range == "B2:B3"
    restored_spec = restored.table(table.name).spec
    assert restored_spec.style is None
    assert restored_spec.totals is None
    assert restored_spec.range == "B2:B3"
    assert restored.cell("B2").value == "Units"
    assert restored.cell("B3").number == 42
    assert restored.cell("B4").value == ""
    parts = table_parts(result)
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    worksheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert definition.attrib["ref"] == "B2:B3"
    assert definition.find("{*}tableStyleInfo") is None
    assert definition.get("totalsRowShown") == "0"
    assert definition.get("totalsRowCount", "0") == "0"
    assert definition.find(".//{*}tableColumn[@totalsRowFunction]") is None
    assert worksheet.find(".//{*}c[@r='B4']") is None


@pytest.mark.parametrize("reference", ["Sales[Amount]", "A2:A2"], ids=["structured", "range"])
@pytest.mark.parametrize(
    ("change", "expected_qty", "expected_cache"),
    [
        ("style", "SUBTOTAL(109,[Qty])", 5),
        ("function", "SUBTOTAL(103,[Qty])", None),
        ("header", "SUBTOTAL(109,[Units])", None),
    ],
)
def test_apply_spec_preserves_unchanged_table_totals(
    reference: str, change: str, expected_qty: str, expected_cache: int | None
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write_matrix(
        "A1",
        [[3, 5]],
        table=ruxcel.TableSpec(
            name="Sales", headers=["Amount", "Qty"], totals={"Amount": "sum", "Qty": "sum"}
        ),
    )
    expression = f"SUBTOTAL(109,{reference})"

    def cached_totals(xml: str) -> str:
        return xml.replace("SUBTOTAL(109,[Amount])</f>", f"{expression}</f><v>3</v>").replace(
            "SUBTOTAL(109,[Qty])</f>", "SUBTOTAL(109,[Qty])</f><v>5</v>"
        )

    data = replace_sheet_xml(source.to_bytes(), cached_totals)
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Sales")
    spec = table.spec
    if change == "style":
        spec.style = "TableStyleDark2"
    elif change == "function":
        spec.totals = {"Amount": "sum", "Qty": "count"}
    else:
        spec.headers = ["Amount", "Units"]
        spec.totals = {"Amount": "sum", "Units": "sum"}

    # Act
    table.apply_spec(spec)
    pending = sheet.cell("A3").formula
    workbook.commit()
    saved = workbook.to_bytes()
    repeated = workbook.to_bytes()

    # Assert
    assert pending.expression == f"={expression}"
    assert pending.cached_value == 3
    for package in saved, repeated:
        xml = ElementTree.fromstring(table_parts(package)["xl/worksheets/sheet1.xml"])
        assert xml.findtext(".//{*}c[@r='A3']/{*}f") == expression
        assert xml.findtext(".//{*}c[@r='A3']/{*}v") == "3"
        assert xml.findtext(".//{*}c[@r='B3']/{*}f") == expected_qty
        expected_value = None if expected_cache is None else str(expected_cache)
        assert xml.findtext(".//{*}c[@r='B3']/{*}v") == expected_value
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    for current in sheet, restored:
        assert current.table("Sales").spec.style == spec.style
        assert current.table("Sales").spec.totals == spec.totals
        assert current.cell("A3").formula.expression == f"={expression}"
        assert current.cell("A3").formula.cached_value == 3
        assert current.cell("B3").formula.expression == f"={expected_qty}"
        assert current.cell("B3").formula.cached_value == expected_cache


def test_apply_spec_regenerates_missing_table_total() -> None:
    # Arrange
    source = replace_sheet_xml(
        _stock_with_totals(False).to_bytes(),
        lambda xml: xml.replace("<f>SUBTOTAL(109,[Value])</f>", ""),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(source)
    report = workbook.worksheet("Report")
    before = report.cell("B3").type
    table = report.table("Stock")
    spec = table.spec
    spec.style = "TableStyleDark2"

    # Act
    table.apply_spec(spec)
    pending = report.cell("B3").formula
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert before is ruxcel.CellType.EMPTY
    assert pending.expression == "=SUBTOTAL(109,[Value])"
    assert not pending.has_cached_value
    xml = ElementTree.fromstring(table_parts(saved)["xl/worksheets/sheet1.xml"])
    assert xml.findtext(".//{*}c[@r='B3']/{*}f") == "SUBTOTAL(109,[Value])"
    assert xml.find(".//{*}c[@r='B3']/{*}v") is None
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.cell("B3").formula.expression == "=SUBTOTAL(109,[Value])"
    assert not restored.cell("B3").formula.has_cached_value


def test_open_edit_apply_spec_removes_and_restores_table_totals() -> None:
    # Arrange
    source = _stock_with_totals(False)
    original = source.worksheet("Report")
    original.cell("B3").set_style(ruxcel.Style(number_format="0.000"))
    original.write("C3", formula=ruxcel.Formula("=C2*2", 4))
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("SUBTOTAL(109,[Value])</f>", "SUBTOTAL(109,[Value])</f><v>1</v>"),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    spec = table.spec
    spec.totals = None

    # Act
    table.apply_spec(spec)
    pending = sheet.cell("B3").type
    workbook.commit()
    removed = workbook.to_bytes()

    # Assert
    assert pending is ruxcel.CellType.EMPTY
    for current in sheet, ruxcel.Workbook.open_read_bytes(removed).worksheet("Report"):
        assert current.table("Stock").spec.totals is None
        assert current.cell("B3").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").style.number_format == "0.000"
        assert current.cell("C3").formula.cached_value == 4
    parts = table_parts(removed)
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.attrib["ref"] == "A1:B2"
    assert definition.find("{*}autoFilter[@ref='A1:B2']") is not None
    assert definition.get("totalsRowCount", "0") == "0"
    assert definition.get("totalsRowShown") == "0"
    assert definition.find(".//{*}tableColumn[@totalsRowFunction]") is None
    xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert xml.find(".//{*}c[@r='B3']/{*}f") is None
    assert xml.find(".//{*}c[@r='B3']/{*}v") is None

    # Arrange
    spec = table.spec
    spec.totals = {"Value": "sum"}

    # Act
    table.apply_spec(spec)
    formula = sheet.cell("B3").formula
    workbook.commit()
    restored = workbook.to_bytes()

    # Assert
    assert formula.expression == "=SUBTOTAL(109,[Value])"
    assert not formula.has_cached_value
    for current in sheet, ruxcel.Workbook.open_edit_bytes(restored).worksheet("Report"):
        assert current.table("Stock").spec.totals == {"Value": "sum"}
        assert current.cell("B3").formula.expression == "=SUBTOTAL(109,[Value])"
        assert current.cell("B3").formula.cached_value is None
        assert current.cell("B3").style.number_format == "0.000"
        assert current.cell("C3").formula.cached_value == 4
    parts = table_parts(restored)
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.attrib["ref"] == "A1:B3"
    assert definition.find("{*}autoFilter[@ref='A1:B2']") is not None
    assert definition.get("totalsRowCount") == "1"
    xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert xml.findtext(".//{*}c[@r='B3']/{*}f") == "SUBTOTAL(109,[Value])"
    assert xml.find(".//{*}c[@r='B3']/{*}v") is None


def table_workbook(opened: bool) -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "D1", [["Item"], ["Books"]], table=ruxcel.TableSpec(header_first_row=True, name="Stock")
    )
    workbook.commit()
    return ruxcel.Workbook.open_edit_bytes(workbook.to_bytes()) if opened else workbook


def table_parts(data: bytes) -> dict[str, bytes]:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        return {
            name: archive.read(name)
            for name in archive.namelist()
            if name.startswith(("xl/worksheets/", "xl/tables/"))
            or name in ("xl/styles.xml", "xl/sharedStrings.xml", "[Content_Types].xml")
        }


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize("operation", ["add_table", "write_matrix", "write_dataframe"])
@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("merge", "range intersects a merge or table"),
        ("table", "range intersects a merge or table"),
        ("totals", "totals must name columns and use a supported function"),
        ("formats", "column_formats must name columns with non-empty formats"),
        ("invalid", "invalid or duplicate table name"),
        ("duplicate", "invalid or duplicate table name"),
    ],
)
def test_table_creation_reports_operation(
    opened: bool, operation: str, case: str, reason: str
) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.write_matrix("A1", [["Item"], [11]])
    if case == "merge":
        sheet.merge("A1:B1")
    before = table_parts(workbook.to_bytes())
    column = "D" if case == "table" else "A"
    address = f"{column}1:{column}2" if operation == "add_table" else f"{column}1"
    spec = ruxcel.TableSpec(
        header_first_row=True,
        name={"invalid": "bad name", "duplicate": "Stock"}.get(case),
        totals={"Missing": "sum"} if case == "totals" else None,
        column_formats={"Missing": "0"} if case == "formats" else None,
    )

    # Act
    if operation == "add_table":
        with pytest.raises(ValueError, match=r"Report!") as error:
            sheet.add_table(address, spec)
    elif operation == "write_matrix":
        with pytest.raises(ValueError, match=r"Report!") as error:
            sheet.write_matrix(address, [["Item"], [22]], table=spec)
    else:
        frame = pytest.importorskip("pyarrow").table({"Item": [22]})
        with pytest.raises(ValueError, match=r"Report!") as error:
            sheet.write_dataframe(address, frame, table=spec)
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert str(error.value) == f"{operation}: Report!{address}: {reason}"
    assert [table.name for table in sheet.tables()] == ["Stock"]
    assert table_parts(saved) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("operation", "address"),
    [
        ("write_matrix", "A1"),
        ("write_dataframe", "A1"),
        ("add_table", "A1:A2"),
        ("ExcelTable.apply_spec", "D1:D2"),
    ],
)
@pytest.mark.parametrize(
    "name", ["A1", "xFd1048576", "aB001", "oRdErS", pytest.param("Name" * 64, id="256-chars")]
)
def test_invalid_table_name_preserves_workbook(
    opened: bool, operation: str, address: str, name: str
) -> None:
    # Arrange
    workbook = table_workbook(opened=False)
    workbook.add_worksheet("Other").write_matrix(
        "A1", [[99]], table=ruxcel.TableSpec(headers=["Value"], name="Orders")
    )
    workbook.worksheet("Report").write_matrix("A1", [["Item"], [11]])
    formula = "=COUNTA(Stock[Item])+SUM(Orders[Value])"
    workbook.worksheet("Report").write("B1", formula=formula)
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    stock = sheet.table("Stock")
    orders = workbook.worksheet("Other").table("Orders")
    before = table_parts(workbook.to_bytes())
    spec = ruxcel.TableSpec(headers=["Qty"], name=name)

    # Act
    if operation == "write_matrix":
        with pytest.raises(ValueError, match=r"invalid or duplicate table name") as error:
            sheet.write_matrix(address, [[22]], table=spec)
    elif operation == "write_dataframe":
        frame = pytest.importorskip("pyarrow").table({"Qty": [22]})
        with pytest.raises(ValueError, match=r"invalid or duplicate table name") as error:
            sheet.write_dataframe(address, frame, table=spec)
    elif operation == "add_table":
        with pytest.raises(ValueError, match=r"invalid or duplicate table name") as error:
            sheet.add_table(address, spec)
    else:
        with pytest.raises(ValueError, match=r"invalid or duplicate table name") as error:
            stock.apply_spec(spec)

    # Assert
    assert str(error.value) == f"{operation}: Report!{address}: invalid or duplicate table name"
    assert (stock.name, stock.top_left.value) == ("Stock", "Item")
    assert (orders.name, orders.top_left.value) == ("Orders", "Value")
    assert sheet.cell("A2").number == 11
    assert sheet.cell("B1").formula.expression == formula
    assert [table.name for table in sheet.tables()] == ["Stock"]

    workbook.commit()
    saved = workbook.to_bytes()
    assert table_parts(saved) == before
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert [table.name for table in restored.tables()] == ["Stock"]
    assert restored.cell("A1").value == "Item"
    assert restored.cell("A2").number == 11
    assert restored.cell("B1").formula.expression == formula
    assert restored.cell("D2").value == "Books"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("created", "renamed"),
    [
        pytest.param("T" * 255, "xFe1", id="max-name-next-column"),
        pytest.param("A1048577", "R" * 255, id="next-row-max-name"),
        pytest.param("A0", "sToCk", id="row-zero-case-only-rename"),
    ],
)
def test_table_name_boundaries(opened: bool, created: str, renamed: str) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    stock = sheet.table("Stock")
    spec = stock.spec
    spec.name = renamed

    # Act
    table = sheet.write_matrix("A1", [[11]], table=ruxcel.TableSpec(headers=["Qty"], name=created))
    stock.apply_spec(spec)
    names_before_commit = (table.name, stock.name)
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert names_before_commit == (table.name, stock.name) == (created, renamed)
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table(created).top_left.value == "Qty"
    assert restored.table(renamed).top_left.value == "Item"
    tables = [
        ElementTree.fromstring(xml)
        for path, xml in table_parts(saved).items()
        if path.startswith("xl/tables/")
    ]
    assert {t.get("ref"): (t.get("name"), t.get("displayName")) for t in tables} == {
        "A1:A2": (created, created),
        "D1:D2": (renamed, renamed),
    }


@pytest.mark.parametrize("name", ["A1", pytest.param("Name" * 64, id="256-chars")])
def test_apply_spec_preserves_existing_table_name(name: str) -> None:
    # Arrange
    part = "xl/tables/table1.xml"
    source = table_workbook(opened=False).to_bytes()
    legacy = replace_zip_part(source, part, lambda xml: xml.replace("Stock", name))
    workbook = ruxcel.Workbook.open_edit_bytes(legacy)
    table = workbook.worksheet("Report").table(name)
    spec = table.spec
    spec.style = "TableStyleMedium4"

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    assert table.name == name
    definition = ElementTree.fromstring(table_parts(saved)[part])
    assert definition.attrib["name"] == definition.attrib["displayName"] == name
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table(name).spec.style == "TableStyleMedium4"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("reserved", "expected"), [((), "Table3"), (("tABle4", "Table5"), "Table6")]
)
def test_auto_table_name_skips_taken_names_after_delete(
    opened: bool, reserved: tuple[str, ...], expected: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    spec = ruxcel.TableSpec(headers=["Value"])
    sheet.write_matrix("A1", [[10]], table=spec)
    sheet.write_matrix("C1", [[20]], table=spec)
    other = workbook.add_worksheet("Other")
    for index, name in enumerate(reserved):
        other.write_matrix(
            f"A{1 + 2 * index}", [[42]], table=ruxcel.TableSpec(headers=["Qty"], name=name)
        )
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    second = sheet.table("Table2")
    sheet.table("Table1").delete()

    # Act
    added = sheet.write_matrix("E1", [[30]], table=spec)
    names_before_commit = (second.name, added.name)
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert names_before_commit == (second.name, added.name) == ("Table2", expected)
    restored = ruxcel.Workbook.open_read_bytes(saved)
    report = restored.worksheet("Report")
    assert report.table("Table2").spec.range == "C1:C2"
    assert report.table(expected).spec.range == "E1:E2"
    assert report.cell("C2").number == 20
    assert report.cell("E2").number == 30
    assert {t.name for t in restored.worksheet("Other").tables()} == set(reserved)
    assert {
        ElementTree.fromstring(xml).attrib["name"]
        for path, xml in table_parts(saved).items()
        if path.startswith("xl/tables/")
    } == {"Table2", expected, *reserved}


def _assert_rejected_headers_preserve_data(
    workbook: ruxcel.Workbook,
    before: dict[str, bytes],
    stock_headers: list[str],
) -> None:
    sheet = workbook.worksheet("Report")
    assert sheet.cell("A2").number == 11
    assert sheet.cell("B2").formula.cached_value == 42
    assert [table.name for table in sheet.tables()] == ["Stock"]

    workbook.commit()
    saved = workbook.to_bytes()
    assert table_parts(saved) == before
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.cell("B2").formula.expression == "=6*7"
    assert restored.table("Stock").spec.headers == stock_headers


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("operation", "address", "headers", "reason"),
    [
        ("write_matrix", "A1", ["Name", "name"], "unique"),
        ("write_dataframe", "A1", None, "unique"),
        ("add_table", "A1:B2", None, "unique"),
        ("write_matrix", "A1", ["ΟΣ", "Οσ"], "unique"),
        ("write_dataframe", "A1", ["Σ", "ς"], "unique"),
        ("add_table", "A1:B2", ["ΟΣ", "Οσ"], "unique"),
        ("write_matrix", "A1", ["Name", ""], "non-empty"),
        ("write_dataframe", "A1", ["Name", ""], "non-empty"),
        ("add_table", "A1:B2", ["Name", ""], "non-empty"),
        ("write_matrix", "A1", ["Name"], "width"),
        ("write_dataframe", "A1", ["Name"], "width"),
        ("add_table", "A1:B2", ["Name"], "width"),
    ],
)
def test_excel_table_rejects_invalid_headers_before_writing(
    opened: bool,
    operation: str,
    address: str,
    headers: list[str] | None,
    reason: str,
) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.write_matrix("A1", [["Café", "CAFÉ"], [11, ruxcel.Formula("=6*7", 42)]])
    if operation == "add_table" and headers is not None:
        workbook.commit()
    before = table_parts(workbook.to_bytes())
    spec = ruxcel.TableSpec(
        headers=headers,
        header_first_row=headers is None,
        totals={"": "sum"} if headers and "" in headers else None,
    )

    # Act
    if operation == "write_matrix":
        with pytest.raises(ValueError, match=reason) as error:
            sheet.write_matrix(address, [[1, 2]], table=spec)
    elif operation == "write_dataframe":
        pyarrow = pytest.importorskip("pyarrow")
        frame = pyarrow.table([[1], [2]], names=["Name", "name"])
        with pytest.raises(ValueError, match=reason) as error:
            sheet.write_dataframe(address, frame, table=spec)
    else:
        with pytest.raises(ValueError, match=reason) as error:
            sheet.add_table(address, spec)

    # Assert
    assert str(error.value).startswith(f"{operation}: Report!{address}:")
    assert sheet.cell("A1").value == "Café"
    assert sheet.cell("B1").value == "CAFÉ"
    _assert_rejected_headers_preserve_data(workbook, before, ["Item"])


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("headers", "address", "reason"),
    [
        (["Name", "Name"], "A1:B2", "unique"),
        (["Café", "CAFÉ"], "A1:B2", "unique"),
        (["Σ", "ς"], "A1:B2", "unique"),
        (["Straße", "STRASSE"], "A1:B2", "unique"),
        (["Value", ""], "A1:B2", "non-empty"),
        (None, "A1:C2", "width"),
        (None, "A1:A2", "width"),
        (["Value"], "A1:B2", "width"),
    ],
    ids=["duplicate", "case", "sigma", "sharp_s", "empty", "expand", "shrink", "short"],
)
def test_excel_table_apply_spec_rejects_invalid_headers(
    opened: bool,
    headers: list[str] | None,
    address: str,
    reason: str,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1",
        [[11, ruxcel.Formula("=6*7", 42)]],
        table=ruxcel.TableSpec(headers=["Value", "Amount"], name="Stock"),
    )
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    before = table_parts(workbook.to_bytes())
    spec = table.spec
    spec.name = "Changed"
    spec.headers = headers
    spec.range = address

    # Act
    with pytest.raises(ValueError, match=reason) as error:
        table.apply_spec(spec)

    # Assert
    assert str(error.value).startswith(f"ExcelTable.apply_spec: Report!{address}:")
    assert table.name == "Stock"
    assert table.spec.headers == ["Value", "Amount"]
    assert table.spec.range == "A1:B2"
    assert sheet.cell("A1").value == "Value"
    assert sheet.cell("B1").value == "Amount"
    _assert_rejected_headers_preserve_data(workbook, before, ["Value", "Amount"])


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_preserves_distinct_unicode_headers(opened: bool) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    headers = ["i", "ı", "İ"]

    # Act
    sheet.write_matrix("A1", [[1, 2, 3]], table=ruxcel.TableSpec(headers=headers, name="Sales"))
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert restored.table("Sales").spec.headers == headers
    assert [restored.cell(cell).value for cell in ("A1", "B1", "C1")] == headers
    definition = ElementTree.fromstring(table_parts(saved)["xl/tables/table2.xml"])
    columns = definition.findall("{*}tableColumns/{*}tableColumn")
    assert [column.attrib["name"] for column in columns] == headers


@pytest.mark.parametrize(
    ("operation", "style", "address"),
    [
        ("write_matrix", "TableStyleMedium04", "A1"),
        ("write_dataframe", "TableStyleDark001", "A1"),
        ("add_table", "TableStyleLight01", "A1:A2"),
        ("ExcelTable.apply_spec", "TableStyleMedium04", "D1:D2"),
    ],
)
def test_excel_table_rejects_style_with_leading_zero(
    operation: str,
    style: str,
    address: str,
) -> None:
    # Arrange
    workbook = table_workbook(opened=False)
    sheet = workbook.worksheet("Report")
    sheet.write_matrix("A1", [["Units"], [42]])
    stock = sheet.table("Stock")
    before = table_parts(workbook.to_bytes())
    spec = (
        stock.spec
        if operation == "ExcelTable.apply_spec"
        else ruxcel.TableSpec(header_first_row=True)
    )
    spec.style = style

    # Act
    if operation == "write_matrix":
        with pytest.raises(ValueError, match="built-in Excel Table style") as error:
            sheet.write_matrix("A1", [["Qty"], [5]], table=spec)
    elif operation == "write_dataframe":
        pyarrow = pytest.importorskip("pyarrow")
        frame = pyarrow.table({"Qty": [5]})
        with pytest.raises(ValueError, match="built-in Excel Table style") as error:
            sheet.write_dataframe("A1", frame, table=spec)
    elif operation == "add_table":
        with pytest.raises(ValueError, match="built-in Excel Table style") as error:
            sheet.add_table("A1:A2", spec)
    else:
        with pytest.raises(ValueError, match="built-in Excel Table style") as error:
            stock.apply_spec(spec)

    # Assert
    assert str(error.value).startswith(f"{operation}: Report!{address}:")
    assert sheet.cell("A1").value == "Units"
    assert sheet.cell("A2").number == 42
    assert stock.spec.style is None
    assert [table.name for table in sheet.tables()] == ["Stock"]
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("operation", "header_first_row"),
    [("write_matrix", False), ("write_matrix", True), ("write_dataframe", True)],
    ids=["explicit", "first_row", "dataframe"],
)
@pytest.mark.parametrize("totals", [False, True], ids=["body", "totals"])
def test_excel_table_rejects_row_overflow(
    opened: bool,
    operation: str,
    header_first_row: bool,
    totals: bool,
) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    address = "A1048575" if totals else "A1048576"
    style = ruxcel.Style(font=ruxcel.Font(bold=True), number_format="0.0000")
    sheet.write(address, number=41, style=style)
    before = table_parts(workbook.to_bytes())
    spec = ruxcel.TableSpec(
        headers=None if header_first_row else ["Value"],
        header_first_row=header_first_row,
        totals={"Value": "sum"} if totals else None,
    )
    rows: list[list[str | int]] = [["Value"], [2]] if header_first_row else [[2]]

    # Act
    if operation == "write_dataframe":
        pyarrow = pytest.importorskip("pyarrow")
        frame = pyarrow.table({"Value": [2]})
        with pytest.raises(ValueError, match="range exceeds worksheet bounds") as error:
            sheet.write_dataframe(address, frame, table=spec)
    else:
        with pytest.raises(ValueError, match="range exceeds worksheet bounds") as error:
            sheet.write_matrix(address, rows, table=spec)

    # Assert
    assert str(error.value).startswith(f"{operation}: Report!{address}:")
    assert sheet.cell(address).number == 41
    assert [table.name for table in sheet.tables()] == ["Stock"]
    workbook.commit()
    saved = workbook.to_bytes()
    assert _xml_values_formats_and_bold(saved)[address] == ("41", "0.0000", True)
    assert table_parts(saved) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_overwrites_pending_fill_through_last_row(opened: bool) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.range("A1048575:B1048575").fill(7)
    spec = ruxcel.TableSpec(headers=["Count"], name="Stats")

    # Act
    table = sheet.write_matrix("B1048575", [[2]], table=spec)

    # Assert
    assert table.top_left.value == "Count"
    assert sheet.cell("A1048575").number == 7
    assert sheet.cell("B1048576").number == 2
    workbook.commit()
    data = workbook.to_bytes()
    parts = table_parts(data)
    table_xml = ElementTree.fromstring(parts["xl/tables/table2.xml"])
    assert table_xml.get("ref") == "B1048575:B1048576"
    (column,) = table_xml.findall(".//{*}tableColumn")
    assert column.get("name") == "Count"
    assert _xml_values_formats_and_bold(data)["B1048576"][0] == "2"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("operation", "keys", "message"),
    [
        ("explicit", ("Order",), "sort key values must have one type"),
        ("first_row", ("Order",), "sort key values must have one type"),
        ("explicit", ("Value", "Order"), "sort key values must have one type"),
        ("explicit", (3,), "sort index is out of bounds"),
        ("dataframe", ("Missing",), "unknown sort column"),
        ("add", ("Order",), "sort key values must have one type"),
    ],
    ids=["explicit", "first_row", "secondary", "invalid_index", "dataframe", "add"],
)
def test_excel_table_rejects_sort_before_writing(
    opened: bool,
    operation: str,
    keys: tuple[str | int, ...],
    message: str,
) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.write_matrix("A1", [[11, 1], [None, "text"]])
    style = ruxcel.Style(font=ruxcel.Font(bold=True), number_format="0.0000")
    sheet.write("A2", formula=ruxcel.Formula("=6*7", 42), style=style)
    workbook.commit()
    before = table_parts(workbook.to_bytes())
    headers = ["Value", "Order"]
    first = operation in ("first_row", "dataframe")
    spec = ruxcel.TableSpec(
        headers=None if first else headers,
        header_first_row=first,
        sort_by=[ruxcel.SortKey(key) for key in keys],
    )
    rows: list[list[str | int]] = [[5, 1], [6, "text"]]
    if operation == "first_row":
        rows.insert(0, [*headers])

    # Act
    if operation == "dataframe":
        pyarrow = pytest.importorskip("pyarrow")
        frame = pyarrow.table({"Value": [5, 6], "Order": [1, 2]})
        with pytest.raises(ValueError, match=message) as error:
            sheet.write_dataframe("A1", frame, table=spec)
    elif operation == "add":
        with pytest.raises(ValueError, match=message) as error:
            sheet.add_table("A1:B2", spec)
    else:
        with pytest.raises(ValueError, match=message) as error:
            sheet.write_matrix("A1", rows, table=spec)

    # Assert
    context = {
        "dataframe": "write_dataframe: Report!A1:",
        "add": "add_table: Report!A1:B2:",
    }.get(operation, "write_matrix: Report!A1:")
    assert str(error.value).startswith(context)
    assert sheet.cell("A1").number == 11
    assert sheet.cell("A2").formula.cached_value == 42
    font = sheet.cell("A2").style.font
    assert font is not None
    assert font.bold
    assert sheet.cell("A2").style.number_format == "0.0000"
    assert [table.name for table in sheet.tables()] == ["Stock"]
    workbook.commit()
    saved = workbook.to_bytes()
    assert table_parts(saved) == before
    assert _xml_values_formats_and_bold(saved)["A2"] == ("42", "0.0000", True)
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.cell("A2").formula.expression == "=6*7"
    assert restored.cell("A2").formula.cached_value == 42
    assert restored.table("Stock").spec.range == "D1:D2"


def _with_xml_date(source: ruxcel.Workbook, address: str, *, linked: bool = False) -> bytes:
    numeric = f'<c r="{address}"><v>99</v></c>'
    dated = f'<c r="{address}" t="d"><v>2026-12-17</v></c>'

    def replace(xml: str) -> str:
        assert numeric in xml
        if linked:
            links = f'<hyperlinks><hyperlink ref="{address}" location="Data!A1"/></hyperlinks>'
            xml = xml.replace("</sheetData>", "</sheetData>" + links)
        return xml.replace(numeric, dated)

    return replace_sheet_xml(source.to_bytes(), replace)


def _assert_xml_date(data: bytes, address: str) -> None:
    root = ElementTree.fromstring(_checked_sheet_xml(data))
    (cell,) = root.findall(f".//{{*}}c[@r='{address}']")
    assert cell.get("t") == "d"
    assert cell.findtext("{*}v") == "2026-12-17"
    assert cell.find("{*}f") is None


@pytest.mark.parametrize(("row", "target"), [("totals", "A1:A3"), ("header", "A3:A5")])
def test_apply_spec_protects_xml_date(row: str, target: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_matrix("A1", [[1]], table=ruxcel.TableSpec(headers=["Value"], name="DataTbl"))
    sheet.write_matrix("A3", [[99]])
    workbook = ruxcel.Workbook.open_edit_bytes(_with_xml_date(source, "A3"))
    table = workbook.worksheet("Data").table("DataTbl")
    spec = table.spec
    spec.name = "Changed"
    if row == "totals":
        spec.totals = {"Value": "sum"}
    else:
        spec.range = target
    before = table_parts(workbook.to_bytes())

    # Act / Assert
    with pytest.raises(
        ValueError, match=rf"ExcelTable.apply_spec: Data!{target}: {row} row is occupied"
    ):
        table.apply_spec(spec)

    # Assert
    assert table.name == "DataTbl"
    assert table.spec.range == "A1:A2"
    assert table.spec.totals is None
    assert workbook.worksheet("Data").cell("A2").number == 1

    # Act
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_edit_bytes(saved).worksheet("Data")

    # Assert
    assert table_parts(saved) == before
    _assert_xml_date(saved, "A3")
    assert restored.table("DataTbl").spec.range == "A1:A2"
    assert restored.table("DataTbl").spec.totals is None
    assert restored.cell("A2").number == 1


@pytest.mark.parametrize(
    ("operation", "context"),
    [
        ("matrix", "write_matrix: Data!A1:"),
        ("dataframe", "write_dataframe: Data!A1:"),
        ("add", "add_table: Data!A1:A2:"),
        ("insert", "add_table: Data!A2:A2:"),
    ],
)
def test_table_creation_rejects_totals_over_xml_date(operation: str, context: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Data").write_matrix("A1", [["Value"], [1], [99]])
    workbook = ruxcel.Workbook.open_edit_bytes(_with_xml_date(source, "A3"))
    sheet = workbook.worksheet("Data")
    spec = ruxcel.TableSpec(header_first_row=True, totals={"Value": "sum"})
    if operation == "insert":
        spec = ruxcel.TableSpec(headers=["Value"], totals={"Value": "sum"})
    before = table_parts(workbook.to_bytes())

    # Act / Assert
    if operation == "matrix":
        with pytest.raises(ValueError, match=rf"{context} totals row is occupied"):
            sheet.write_matrix("A1", [["Value"], [5]], table=spec)
    elif operation == "dataframe":
        frame = pytest.importorskip("pyarrow").table({"Value": [5]})
        with pytest.raises(ValueError, match=rf"{context} totals row is occupied"):
            sheet.write_dataframe("A1", frame, table=spec)
    else:
        with pytest.raises(ValueError, match=rf"{context} totals row is occupied"):
            sheet.add_table("A2:A2" if operation == "insert" else "A1:A2", spec)

    # Assert
    assert sheet.tables() == []
    assert sheet.cell("A2").number == 1

    # Act
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Data")

    # Assert
    assert table_parts(saved) == before
    _assert_xml_date(saved, "A3")
    assert restored.tables() == []
    assert restored.cell("A2").number == 1


def _open_table_with_total_cell(cell: str) -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    source.add_worksheet("Data").write_matrix(
        "A1",
        [[1]],
        table=ruxcel.TableSpec(headers=["Value"], name="DataTbl", totals={"Value": "sum"}),
    )
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace('<c r="A3"><f>SUBTOTAL(109,[Value])</f></c>', cell),
    )
    return ruxcel.Workbook.open_edit_bytes(data)


def test_apply_spec_preserves_xml_date_under_existing_total() -> None:
    # Arrange
    workbook = _open_table_with_total_cell('<c r="A3" t="d"><v>2026-12-17</v></c>')
    table = workbook.worksheet("Data").table("DataTbl")
    spec = table.spec
    spec.totals = {"Value": "max"}
    before = table_parts(workbook.to_bytes())

    # Act / Assert
    with pytest.raises(ValueError, match="totals row is occupied"):
        table.apply_spec(spec)

    # Assert
    assert table_parts(workbook.to_bytes()) == before
    assert table.spec.totals == {"Value": "sum"}

    # Arrange
    spec = table.spec
    spec.style = "TableStyleDark2"

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Data")

    # Assert
    assert restored.table("DataTbl").spec.style == "TableStyleDark2"
    _assert_xml_date(saved, "A3")


@pytest.mark.parametrize(("name", "header"), [("RenamedTbl", "Value"), ("DataTbl", "Amount")])
@pytest.mark.parametrize("kind", ["xml_date", "formula"])
def test_apply_spec_renames_table_or_header_with_existing_total(
    name: str, header: str, kind: str
) -> None:
    # Arrange
    cell = (
        '<c r="A3" t="d"><v>2026-12-17</v></c>'
        if kind == "xml_date"
        else '<c r="A3"><f>SUBTOTAL(109,DataTbl[Value])</f></c>'
    )
    workbook = _open_table_with_total_cell(cell)
    table = workbook.worksheet("Data").table("DataTbl")
    spec = table.spec
    if name != "DataTbl":
        spec.name = name
    else:
        spec.headers = [header]
        spec.totals = {header: "sum"}

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    repeated = reopened.to_bytes()

    # Assert
    for current in table, reopened.worksheet("Data").table(name):
        assert current.name == name
        assert current.spec.headers == [header]
        assert current.spec.totals == {header: "sum"}
    for data in saved, repeated:
        parts = table_parts(data)
        definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
        assert definition.get("name") == definition.get("displayName") == name
        column = definition.find(".//{*}tableColumn")
        assert column is not None
        assert column.get("name") == header
        assert column.get("totalsRowFunction") == "sum"
        if kind == "xml_date":
            _assert_xml_date(data, "A3")
        else:
            sheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
            assert sheet.findtext(".//{*}c[@r='A3']/{*}f") == f"SUBTOTAL(109,[{header}])"


@pytest.mark.parametrize(("key", "linked"), [("Label", False), ("Value", False), ("Value", True)])
@pytest.mark.parametrize(
    ("operation", "context"),
    [
        ("apply", "ExcelTable.apply_spec: Data!A1:B4:"),
        ("add", "add_table: Data!A1:B3:"),
        ("insert", "add_table: Data!A2:B3:"),
    ],
)
def test_table_sort_rejects_xml_date(operation: str, context: str, key: str, linked: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    spec = ruxcel.TableSpec(header_first_row=True, name="DataTbl")
    sheet.write_matrix("A1", [["Value", "Label"], [2, 99], [1, 11]])
    if operation == "apply":
        sheet.add_table("A1:B3", spec)
    data = _with_xml_date(source, "B2", linked=linked)
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Data")
    if operation == "apply":
        spec = sheet.table("DataTbl").spec
    elif operation == "insert":
        spec = ruxcel.TableSpec(headers=["Value", "Label"])
    spec.sort_by = [ruxcel.SortKey(key)]
    spec.name = "Sorted"
    spec.totals = {"Value": "sum"}
    before = table_parts(workbook.to_bytes())

    # Act / Assert
    if operation == "apply":
        with pytest.raises(ValueError, match=rf"{context} .*B2"):
            sheet.table("DataTbl").apply_spec(spec)
    else:
        with pytest.raises(ValueError, match=rf"{context} .*B2"):
            sheet.add_table("A2:B3" if operation == "insert" else "A1:B3", spec)

    # Assert
    names = ["DataTbl"] if operation == "apply" else []
    assert [table.name for table in sheet.tables()] == names
    assert sheet.cell("A2").number == 2
    assert sheet.cell("B3").number == 11

    # Act
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_edit_bytes(saved).worksheet("Data")

    # Assert
    assert table_parts(saved) == before
    _assert_xml_date(saved, "B2")
    assert [table.name for table in restored.tables()] == names
    assert restored.cell("A2").number == 2
    assert restored.cell("A3").number == 1
    assert restored.cell("B3").number == 11
    if linked:
        assert restored.cell("B2").link.url == "Data!A1"


@pytest.mark.parametrize("linked", [False, True])
def test_table_sort_protects_xml_date_after_render_and_insert(linked: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_column("A1", ["{{#rows}}", "{{ item.id }}", "{{/rows}}"])
    sheet.write_matrix(
        "A4",
        [["Value", "Label"], [2, 99], [1, 11]],
        table=ruxcel.TableSpec(header_first_row=True, name="DataTbl"),
    )
    template = ruxcel.Workbook.open_template_bytes(_with_xml_date(source, "B5", linked=linked))
    workbook = template.render({"rows": [{"id": 7}]})
    sheet = workbook.worksheet("Data")
    sheet.insert_rows(1)
    sheet.cell("B4").set_style(ruxcel.Style(number_format="yyyy-mm-dd"))
    workbook.commit()
    table = sheet.table("DataTbl")
    spec = table.spec
    spec.sort_by = [ruxcel.SortKey("Value")]
    before = table_parts(workbook.to_bytes())

    # Act / Assert
    with pytest.raises(ValueError, match=r"ExcelTable.apply_spec: Data!A3:B5: .*B4"):
        table.apply_spec(spec)

    # Act
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    repeated = reopened.to_bytes()

    # Assert
    assert table_parts(saved) == before
    for data in saved, repeated:
        _assert_xml_date(data, "B4")
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Data")
        assert restored.table("DataTbl").spec.range == "A3:B5"
        assert restored.cell("B4").style.number_format == "yyyy-mm-dd"
        if linked:
            assert restored.cell("B4").link.url == "Data!A1"


@pytest.mark.parametrize("operation", ["styled_blank", "clear", "blank", "replace"])
def test_table_sort_uses_current_value_after_xml_date(operation: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_matrix("A1", [["Value", "Label"], [2, 99], [1, 11]])
    if operation == "styled_blank":
        sheet.write("B2", blank=True, style=ruxcel.Style(number_format="0.000"))
        data = source.to_bytes()
    else:
        data = _with_xml_date(source, "B2")
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Data")
    if operation == "clear":
        sheet.cell("B2").clear()
    elif operation == "blank":
        sheet.write_matrix("B2", [[None]])
    elif operation == "replace":
        sheet.write_matrix("B2", [[6]])
    workbook.commit()
    spec = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey("Label")])

    # Act
    table = sheet.add_table("A1:B3", spec)
    workbook.commit()
    table.apply_spec(spec)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Data")

    # Assert
    assert b"2026-12-17" not in _checked_sheet_xml(saved)
    for current in sheet, restored:
        if operation == "replace":
            assert current.cell("A2").number == 2
            assert current.cell("B2").number == 6
            assert current.cell("B3").number == 11
        else:
            assert current.cell("A2").number == 1
            assert current.cell("B2").number == 11
            assert current.cell("B3").type is ruxcel.CellType.EMPTY
        if operation == "styled_blank":
            assert current.cell("B3").style.number_format == "0.000"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize("operation", ["matrix", "dataframe", "add", "add_with_headers"])
def test_excel_table_rejects_occupied_totals_row(opened: bool, operation: str) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.write_matrix("A1", [["Value"], [11]])
    sheet.range("A3:A3").fill(7)
    spec = ruxcel.TableSpec(header_first_row=True, totals={"Value": "sum"})
    if operation == "add_with_headers":
        workbook.commit()
        spec = ruxcel.TableSpec(headers=["Value"], totals={"Value": "sum"})
    before = table_parts(workbook.to_bytes())

    # Act
    if operation == "matrix":
        with pytest.raises(ValueError, match="totals row") as error:
            sheet.write_matrix("A1", [["Value"], [5]], table=spec)
    elif operation == "dataframe":
        pyarrow = pytest.importorskip("pyarrow")
        frame = pyarrow.table({"Value": [5]})
        with pytest.raises(ValueError, match="totals row") as error:
            sheet.write_dataframe("A1", frame, table=spec)
    else:
        with pytest.raises(ValueError, match="totals row") as error:
            sheet.add_table("A1:A2", spec)

    # Assert
    context = {
        "dataframe": "write_dataframe: Report!A1:",
        "matrix": "write_matrix: Report!A1:",
    }.get(operation, "add_table: Report!A1:A2:")
    assert str(error.value).startswith(context)
    assert sheet.cell("A2").number == 11
    assert sheet.cell("A3").number == 7
    assert [table.name for table in sheet.tables()] == ["Stock"]
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("rows", "original_range"),
    [([[1]], "A1:A2"), ([[1], [2]], "A1:A3")],
    ids=["below", "shrink"],
)
def test_excel_table_apply_spec_rejects_occupied_totals_row(
    opened: bool, rows: list[list[int]], original_range: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1", rows, table=ruxcel.TableSpec(headers=["Value"], name="Stock")
    )
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    sheet.write_matrix("A3", [[ruxcel.Formula("=3+4", 7)]])
    spec = table.spec
    spec.name = "Changed"
    spec.range = "A1:A2"
    spec.totals = {"Value": "sum"}
    spec.column_formats = {"Value": "0.000"}

    # Act
    with pytest.raises(ValueError, match="totals row is occupied") as error:
        table.apply_spec(spec)

    # Assert
    assert str(error.value).startswith("ExcelTable.apply_spec: Report!A1:A3:")
    assert table.name == "Stock"
    assert table.spec.range == original_range
    assert table.spec.totals is None
    assert sheet.cell("A2").style.number_format == "General"
    assert sheet.cell("A3").formula.cached_value == 7

    # Act
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert restored.table("Stock").spec.range == original_range
    assert restored.cell("A3").formula.expression == "=3+4"
    assert restored.cell("A3").formula.cached_value == 7
    parts = table_parts(saved)
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.get("ref") == original_range
    assert definition.find(".//{*}tableColumn[@totalsRowFunction]") is None
    worksheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert worksheet.findtext(".//{*}c[@r='A3']/{*}f") == "3+4"
    assert worksheet.findtext(".//{*}c[@r='A3']/{*}v") == "7"


def _sales_with_totals(opened: bool) -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "A1", [[5]], table=ruxcel.TableSpec(name="Sales", headers=["One"], totals={"One": "sum"})
    )
    sheet.write_row("A4", [4, 7])
    workbook.commit()
    return ruxcel.Workbook.open_edit_bytes(workbook.to_bytes()) if opened else workbook


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("column", ["A", "B"], ids=["old_total", "blank"])
def test_apply_spec_places_header_on_resized_table(opened: bool, column: str) -> None:
    # Arrange
    workbook = _sales_with_totals(opened)
    sheet = workbook.worksheet("Report")
    header = f"{column}3"
    total = f"{column}5"
    sheet.cell(header).set_style(ruxcel.Style(number_format="0.000"))
    table = sheet.table("Sales")
    spec = table.spec
    spec.range = f"{header}:{total}"

    # Act
    table.apply_spec(spec)
    pending = table.top_left.value
    workbook.commit()
    saved = workbook.to_bytes()
    repeated = workbook.to_bytes()

    # Assert
    assert pending == "One"
    restored = ruxcel.Workbook.open_read_bytes(repeated).worksheet("Report")
    for current in sheet, restored:
        assert current.table("Sales").spec.range == spec.range
        assert current.table("Sales").spec.headers == ["One"]
        assert current.cell(header).value == "One"
        assert current.cell(header).style.number_format == "0.000"
        assert current.cell("A1").value == "One"
        assert current.cell("A2").number == 5
        assert current.cell("A4").number == 4
        assert current.cell("B4").number == 7
        assert current.cell(total).formula.expression == "=SUBTOTAL(109,[One])"
    parts = table_parts(saved)
    assert table_parts(repeated) == parts
    assert _xml_report_text(saved)[header] == "One"
    xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert xml.find(".//{*}c[@r='A3']/{*}f") is None
    assert xml.findtext(f".//{{*}}c[@r='{total}']/{{*}}f") == "SUBTOTAL(109,[One])"
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.get("ref") == spec.range
    assert definition.find(".//{*}tableColumn[@name='One'][@totalsRowFunction='sum']") is not None


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("target", "headers"),
    [
        ("B3:B5", ["One"]),
        ("B3:B5", ["Two"]),
        ("A3:B5", ["One", "Two"]),
        ("A2:A5", ["One"]),
    ],
    ids=["same_name", "renamed", "last_conflicts", "body"],
)
def test_apply_spec_rejects_occupied_header(opened: bool, target: str, headers: list[str]) -> None:
    # Arrange
    workbook = _sales_with_totals(opened)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Sales")
    sheet.write_matrix("B3", [["Another"]])
    before = table_parts(workbook.to_bytes())
    spec = table.spec
    spec.range = target
    spec.name = "Moved"
    spec.headers = headers
    spec.totals = {headers[0]: "max"}

    # Act / Assert
    with pytest.raises(ValueError, match=rf"ExcelTable.apply_spec: Report!{target}: header"):
        table.apply_spec(spec)

    # Assert
    assert table.name == "Sales"
    assert table.spec.range == "A1:A3"
    assert table.spec.headers == ["One"]
    assert table.spec.totals == {"One": "sum"}
    assert sheet.cell("A2").number == 5
    assert sheet.cell("A3").formula.expression == "=SUBTOTAL(109,[One])"
    assert sheet.cell("B3").value == "Another"

    # Act
    workbook.commit()

    # Assert
    assert table_parts(workbook.to_bytes()) == before


def _open_group_across_b3(source: ruxcel.Workbook, kind: str) -> ruxcel.Workbook:
    sheet = source.worksheet("Report")
    if kind == "link":
        sheet.write("A3", link="https://example.com")
    else:
        sheet.write("A3", formula="=SEQUENCE(1,2)")

    def extend_group(xml: str) -> str:
        if kind == "array":
            xml = xml.replace('<c r="A3" cm="1">', '<c r="A3">')
        return xml.replace('ref="A3"', 'ref="A3:B3"')

    data = replace_sheet_xml(source.to_bytes(), extend_group)
    xml = ElementTree.fromstring(table_parts(data)["xl/worksheets/sheet1.xml"])
    assert xml.find(".//{*}c[@r='B3']") is None
    assert xml.find(".//*[@ref='A3:B3']") is not None
    return ruxcel.Workbook.open_edit_bytes(data)


@pytest.mark.parametrize(
    ("kind", "reason"),
    [("link", "header row is occupied"), ("array", "array formula"), ("spill", "spill formula")],
)
def test_apply_spec_rejects_header_over_grouped_cell(kind: str, reason: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_matrix("B1", [[1]], table=ruxcel.TableSpec(headers=["Value"], name="Stock"))
    sheet.write("B4", number=4)
    workbook = _open_group_across_b3(source, kind)
    before = table_parts(workbook.to_bytes())
    table = workbook.worksheet("Report").table("Stock")
    spec = table.spec
    spec.range = "B3:B4"
    spec.headers = ["Amount"]

    # Act / Assert
    with pytest.raises(ValueError, match=rf"ExcelTable.apply_spec: Report!B3:B4: .*{reason}"):
        table.apply_spec(spec)

    # Assert
    assert table.spec.range == "B1:B2"
    assert table.top_left.value == "Value"
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize(
    ("operation", "context"),
    [
        ("apply_spec", "ExcelTable.apply_spec: Report!B1:B3:"),
        ("add_table", "add_table: Report!B1:B2:"),
        ("add_with_headers", "add_table: Report!B2:B2:"),
        ("matrix", "write_matrix: Report!B1:"),
    ],
)
@pytest.mark.parametrize(
    ("kind", "reason"),
    [("link", "totals row is occupied"), ("array", "array formula"), ("spill", "spill formula")],
)
def test_excel_table_rejects_totals_over_grouped_cell(
    operation: str, context: str, kind: str, reason: str
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    if operation == "apply_spec":
        report.write_matrix("B1", [[1]], table=ruxcel.TableSpec(headers=["Value"], name="Stock"))
    else:
        report.write_matrix("B1", [["Value"], [1]])
    workbook = _open_group_across_b3(source, kind)
    sheet = workbook.worksheet("Report")
    before = table_parts(workbook.to_bytes())
    if operation == "apply_spec":
        spec = sheet.table("Stock").spec
    elif operation == "add_table":
        spec = ruxcel.TableSpec(header_first_row=True)
    else:
        spec = ruxcel.TableSpec(headers=["Value"])
    spec.totals = {"Value": "sum"}

    # Act
    if operation == "apply_spec":
        with pytest.raises(ValueError, match=reason) as error:
            sheet.table("Stock").apply_spec(spec)
    elif operation == "matrix":
        with pytest.raises(ValueError, match=reason) as error:
            sheet.write_matrix("B1", [[2]], table=spec)
    else:
        with pytest.raises(ValueError, match=reason) as error:
            sheet.add_table("B2:B2" if operation == "add_with_headers" else "B1:B2", spec)

    # Assert
    assert str(error.value).startswith(context)
    ranges = ["B1:B2"] if operation == "apply_spec" else []
    assert [table.spec.range for table in sheet.tables()] == ranges
    assert sheet.cell("B2").number == 1

    # Act
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert table_parts(saved) == before
    for current in sheet, restored:
        if kind == "link":
            assert current.cell("B3").link.url == "https://example.com"
        else:
            assert current.cell("A3").formula.expression.endswith("SEQUENCE(1,2)")
            assert current.cell("B3").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("kind", ["link", "array", "spill"])
def test_apply_spec_preserves_group_beside_existing_totals(kind: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write_matrix(
        "B1",
        [[1, 2]],
        table=ruxcel.TableSpec(headers=["Value", "Count"], name="Stock", totals={"Count": "sum"}),
    )
    workbook = _open_group_across_b3(source, kind)
    table = workbook.worksheet("Report").table("Stock")
    spec = table.spec
    spec.style = "TableStyleDark2"

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert restored.table("Stock").spec.style == "TableStyleDark2"
    assert restored.cell("C3").formula.expression == "=SUBTOTAL(109,[Count])"
    before = table_parts(saved)
    xml = ElementTree.fromstring(before["xl/worksheets/sheet1.xml"])
    assert xml.find(".//*[@ref='A3:B3']") is not None
    assert xml.find(".//{*}c[@r='B3']") is None

    # Arrange
    spec = table.spec
    spec.totals = {"Value": "sum", "Count": "sum"}

    # Act
    with pytest.raises(ValueError, match=r"ExcelTable.apply_spec: Report!B1:C3:"):
        table.apply_spec(spec)
    workbook.commit()
    result = workbook.to_bytes()

    # Assert
    assert table.spec.totals == {"Count": "sum"}
    assert table_parts(result) == before


def _stock_with_totals(opened: bool) -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "A1",
        [["Item", "Value"], ["Books", 1]],
        table=ruxcel.TableSpec(header_first_row=True, name="Stock", totals={"Value": "sum"}),
    )
    sheet.write_matrix("C1", [["Count"], [2]])
    workbook.commit()
    return ruxcel.Workbook.open_edit_bytes(workbook.to_bytes()) if opened else workbook


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("target", "headers", "occupied"),
    [("B1:C3", ["Value", "Count"], "C3"), ("A1:B4", ["Item", "Value"], "B4")],
    ids=["shift_columns", "move_down"],
)
def test_excel_table_apply_spec_rejects_moving_totals_onto_data(
    opened: bool, target: str, headers: list[str], occupied: str
) -> None:
    # Arrange
    workbook = _stock_with_totals(opened)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    sheet.write(occupied, number=7)
    before = table_parts(workbook.to_bytes())
    spec = table.spec
    spec.range = target
    spec.headers = headers
    spec.totals = {"Value": "max"}

    # Act
    with pytest.raises(ValueError, match="totals row is occupied") as error:
        table.apply_spec(spec)

    # Assert
    assert str(error.value).startswith(f"ExcelTable.apply_spec: Report!{target}:")
    assert table.spec.range == "A1:B3"
    assert table.spec.headers == ["Item", "Value"]
    assert table.spec.totals == {"Value": "sum"}
    assert sheet.cell(occupied).number == 7

    # Act
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert table_parts(saved) == before
    assert restored.cell(occupied).number == 7
    assert restored.cell("B3").formula.expression == "=SUBTOTAL(109,[Value])"


def test_excel_table_apply_spec_preserves_data_beside_existing_totals() -> None:
    # Arrange
    source = replace_sheet_xml(
        _stock_with_totals(False).to_bytes(),
        lambda xml: xml.replace('<c r="B3"', '<c r="A3"><v>7</v></c><c r="B3"'),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(source)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    spec = table.spec
    spec.totals = {"Item": "count", "Value": "sum"}

    # Act
    with pytest.raises(ValueError, match="totals row is occupied"):
        table.apply_spec(spec)

    # Assert
    assert table.spec.totals == {"Value": "sum"}
    assert sheet.cell("A3").number == 7

    # Arrange
    spec = table.spec
    spec.style = "TableStyleDark2"

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    assert_package_relationships(saved)
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table("Stock").spec.style == "TableStyleDark2"
    assert restored.cell("A3").number == 7
    assert restored.cell("B3").formula.expression == "=SUBTOTAL(109,[Value])"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_apply_spec_reuses_own_totals(opened: bool) -> None:
    # Arrange
    workbook = _stock_with_totals(opened)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    spec = table.spec
    spec.range = "B1:C3"
    spec.headers = ["Value", "Count"]
    spec.totals = {"Value": "max", "Count": "sum"}

    # Act
    table.apply_spec(spec)
    pending = [sheet.cell(col).formula.expression for col in ("B3", "C3")]
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert table.spec.range == "B1:C3"
    assert table.spec.totals == {"Value": "max", "Count": "sum"}
    assert pending == ["=SUBTOTAL(104,[Value])", "=SUBTOTAL(109,[Count])"]
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table("Stock").spec.range == "B1:C3"
    assert restored.table("Stock").spec.totals == {"Value": "max", "Count": "sum"}
    assert restored.cell("A2").value == "Books"
    assert restored.cell("B2").number == 1
    assert restored.cell("C2").number == 2
    for current in sheet, restored:
        assert [current.cell(f"{col}1").value for col in "ABC"] == ["Item", "Value", "Count"]
        assert [current.cell(f"{col}3").formula.expression for col in "BC"] == pending
        assert all(not current.cell(f"{col}3").formula.has_cached_value for col in "BC")
    definition = ElementTree.fromstring(table_parts(saved)["xl/tables/table1.xml"])
    assert definition.get("ref") == "B1:C3"
    assert definition.find("{*}autoFilter[@ref='B1:C2']") is not None


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_apply_spec_moves_totals_below_sorted_body(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "A1",
        [["Amount", "M\rX"], [3, 5]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales", totals={"Amount": "sum"}),
    )
    sheet.write_matrix("A4", [[2, 4]])
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    table = sheet.table("Sales")
    spec = table.spec
    spec.range = "A1:B5"
    spec.totals = {"M\rX": "average"}
    spec.sort_by = [ruxcel.SortKey("Amount")]

    # Act
    table.apply_spec(spec)
    pending = sheet.cell("B5").formula.expression
    workbook.commit()
    data = workbook.to_bytes()

    # Assert
    assert pending == "=SUBTOTAL(101,B2:B4)"
    for current in sheet, ruxcel.Workbook.open_read_bytes(data).worksheet("Report"):
        assert [current.cell(f"A{row}").number for row in (2, 3)] == [2, 3]
        assert [current.cell(f"B{row}").number for row in (2, 3)] == [4, 5]
        assert current.cell("A4").type is ruxcel.CellType.EMPTY
        assert current.cell("B5").formula.expression == pending
        assert current.table("Sales").spec.totals == {"M\rX": "average"}
    parts = table_parts(data)
    worksheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert [node.text for node in worksheet.findall(".//{*}c/{*}f")] == ["SUBTOTAL(101,B2:B4)"]
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.find("{*}autoFilter[@ref='A1:B4']") is not None


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize(
    ("target", "existing", "requested"),
    [
        ("A1048575:A1048576", None, {"Value": "sum"}),
        ("A1048575:A1048577", {"Value": "sum"}, None),
        ("A1:A1", {"Value": "sum"}, None),
        ("A5:A5", {"Value": "sum"}, None),
        ("B1:B1", {"Value": "sum"}, {"Value": "max"}),
    ],
    ids=["past_last_row", "bad_address", "remove_first", "remove_inverted", "overlap_header"],
)
def test_excel_table_apply_spec_rejects_invalid_totals_range(
    opened: bool,
    target: str,
    existing: dict[str, str] | None,
    requested: dict[str, str] | None,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1", [[1]], table=ruxcel.TableSpec(headers=["Value"], name="Stock", totals=existing)
    )
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    workbook.commit()
    table = workbook.worksheet("Report").table("Stock")
    before = table_parts(workbook.to_bytes())
    spec = table.spec
    spec.range = target
    spec.totals = requested
    spec.sort_by = [ruxcel.SortKey("Value")]

    # Act
    with pytest.raises(ValueError, match="range") as error:
        table.apply_spec(spec)

    # Assert
    assert str(error.value).startswith(f"ExcelTable.apply_spec: Report!{target}:")
    assert table.spec.range == ("A1:A3" if existing else "A1:A2")
    assert table.spec.totals == existing

    # Act
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert table_parts(saved) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_apply_spec_adds_and_removes_totals_at_last_row(opened: bool) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    sheet.write_matrix("A1048574", [["Item"], [5]])
    sheet.write("D3", number=7)
    spec = table.spec
    spec.range = "A1048574:A1048575"
    spec.totals = {"Item": "sum"}

    # Act
    table.apply_spec(spec)
    workbook.commit()

    # Assert
    assert table.spec.range == "A1048574:A1048576"
    assert table.spec.totals == {"Item": "sum"}
    parts = table_parts(workbook.to_bytes())
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.get("ref") == "A1048574:A1048576"
    assert definition.find(".//{*}tableColumn[@totalsRowFunction='sum']") is not None

    # Arrange
    spec = table.spec
    spec.range = "D1:D3"
    spec.totals = None

    # Act
    table.apply_spec(spec)
    workbook.commit()

    # Assert
    updated = table.spec
    assert updated.range == "D1:D2"
    assert updated.totals is None
    assert sheet.cell("D3").number == 7
    parts = table_parts(workbook.to_bytes())
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.get("ref") == "D1:D2"
    assert definition.find(".//{*}tableColumn[@totalsRowFunction]") is None
    worksheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert worksheet.findtext(".//{*}c[@r='D3']/{*}v") == "7"
    assert worksheet.findtext(".//{*}c[@r='A1048575']/{*}v") == "5"


@pytest.mark.parametrize("read_first", [False, True], ids=["unread", "read"])
def test_add_table_preserves_dependent_array_formula(read_first: bool) -> None:
    # Arrange
    workbook = _dependent_array_workbook("f")
    other = workbook.worksheet("Other")
    if read_first:
        _ = other.cell("A1").formula

    # Act
    workbook.worksheet("Report").add_table("A2:A2", ruxcel.TableSpec(headers=["Value"]))
    visible = other.cell("A1").value
    saved = workbook.to_bytes()
    workbook.commit()
    repeated = workbook.to_bytes()

    # Assert
    assert visible == "=Report!A3:A4"
    assert other.cell("A1").formula.expression == "=Report!A3:A4"
    for data in saved, repeated:
        parts = table_parts(data)
        xml = ElementTree.fromstring(parts["xl/worksheets/sheet2.xml"])
        formula = xml.find(".//{*}c[@r='A1']/{*}f")
        assert formula is not None
        assert formula.text == "Report!A3:A4"
        assert formula.get("t") == "array"
        assert formula.get("ref") == "A1:A2"
        assert ElementTree.fromstring(parts["xl/tables/table1.xml"]).get("ref") == "A2:A3"
        reopened = ruxcel.Workbook.open_edit_bytes(data)
        assert reopened.worksheet("Report").cell("A3").number == 7
        dependent = reopened.worksheet("Other")
        assert dependent.cell("A1").formula.expression == "=Report!A3:A4"

        # Act / Assert
        for address in ("A1", "A2"):
            with pytest.raises(ValueError, match="array formula"):
                dependent.write(address, number=1)

        # Act
        dependent.range("A1:A2").clear()

        # Assert
        assert dependent.cell("A1").type is ruxcel.CellType.EMPTY
        assert dependent.cell("A2").type is ruxcel.CellType.EMPTY


def _report_with_array(group: str | None) -> ruxcel.Workbook:
    if group is None:
        anchor, tag = "B2", '<f t="array">'
    else:
        anchor, tag = group.split(":")[0], f'<f t="array" ref="{group}">'

    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A2", number=7)
    report.write(anchor, formula="=A2:A3")
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<f>", tag))
    return ruxcel.Workbook.open_edit_bytes(data)


def test_add_table_shifts_array_formula_on_same_sheet() -> None:
    # Arrange
    workbook = _report_with_array("B2:B3")
    report = workbook.worksheet("Report")

    # Act
    report.add_table("A2:A2", ruxcel.TableSpec(headers=["Value"]))
    visible = report.cell("B3").value
    workbook.commit()
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    assert visible == "=A3:A4"
    xml = ElementTree.fromstring(table_parts(saved)["xl/worksheets/sheet1.xml"])
    assert xml.findtext(".//{*}c[@r='B3']/{*}f[@t='array'][@ref='B3:B4']") == "A3:A4"
    for sheet in report, reopened.worksheet("Report"):
        assert sheet.cell("B2").type is ruxcel.CellType.EMPTY
        assert sheet.cell("B3").formula.expression == "=A3:A4"

        # Act / Assert
        with pytest.raises(ValueError, match="array formula"):
            sheet.write("B4", number=1)

        # Act
        sheet.write("B2", number=2)

        # Assert
        assert sheet.cell("B2").number == 2


@pytest.mark.parametrize(
    ("group", "reason"),
    [
        ("B1:B2", "range intersects a merge or formula group"),
        ("B2:B1048576", "insertion exceeds worksheet bounds"),
    ],
)
def test_add_table_rejects_invalid_array_shift(group: str, reason: str) -> None:
    # Arrange
    workbook = _report_with_array(group)
    report = workbook.worksheet("Report")
    before = table_parts(workbook.to_bytes())

    # Act
    with pytest.raises(ValueError, match=reason) as error:
        report.add_table("A2:A2", ruxcel.TableSpec(headers=["Value"]))

    # Assert
    assert str(error.value) == f"add_table: Report!A2:A2: {reason}"
    assert report.tables() == []
    assert report.cell("A2").number == 7
    assert report.cell(group.split(":")[0]).formula.expression == "=A2:A3"
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize("totals", [None, {"Value": "sum"}], ids=["no-totals", "totals"])
def test_add_table_reports_array_without_range(totals: dict[str, str] | None) -> None:
    # Arrange
    workbook = _report_with_array(None)
    report = workbook.worksheet("Report")
    spec = ruxcel.TableSpec(headers=["Value"], totals=totals)
    before = table_parts(workbook.to_bytes())

    # Act
    with pytest.raises(ValueError, match=r"array formula has no range") as error:
        report.add_table("A2:A2", spec)

    # Assert
    assert str(error.value) == (
        "add_table: Report!A2:A2: Report!B2: formula group: array formula has no range"
    )
    assert report.tables() == []
    assert report.cell("A2").number == 7
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize("serialize_first", [False, True], ids=["pending", "serialized"])
@pytest.mark.parametrize(
    ("sheet", "shifted_address", "sheet_number"), [("Report", "B3", 1), ("Calc", "B2", 2)]
)
def test_add_table_requires_commit_before_header_insertion(
    opened: bool, serialize_first: bool, sheet: str, shifted_address: str, sheet_number: int
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", number=33)
    workbook.add_worksheet("Calc")
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    dependent = workbook.worksheet(sheet)
    spec = ruxcel.TableSpec(headers=["Name"])
    dependent.write_matrix("B2", [[ruxcel.Formula("=Report!A1", 33)]])
    before = table_parts(workbook.to_bytes()) if serialize_first else None

    # Act / Assert
    with pytest.raises(ValueError, match=r"^add_table: Report!A1:A1: .*commit\(\)"):
        report.add_table("A1:A1", spec)

    # Assert
    assert report.tables() == []
    assert report.cell("A1").number == 33
    assert dependent.cell("B2").formula.expression == "=Report!A1"
    if before is not None:
        assert table_parts(workbook.to_bytes()) == before

    # Act
    workbook.commit()
    report.add_table("A1:A1", spec)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    for book in workbook, restored:
        current = book.worksheet("Report")
        assert [table.spec.range for table in current.tables()] == ["A1:A2"]
        assert current.cell("A1").value == "Name"
        assert current.cell("A2").number == 33
        formula = book.worksheet(sheet).cell(shifted_address).formula
        assert formula.expression == "=Report!A2"
        assert formula.cached_value == 33
    parts = table_parts(saved)
    xml = ElementTree.fromstring(parts[f"xl/worksheets/sheet{sheet_number}.xml"])
    assert xml.findtext(f".//{{*}}c[@r='{shifted_address}']/{{*}}f") == "Report!A2"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize("serialize_first", [False, True], ids=["pending", "serialized"])
@pytest.mark.parametrize(("sheet", "higher_rank"), [("Report", 3), ("Calc", 2)])
def test_add_table_requires_commit_before_sorting(
    opened: bool, serialize_first: bool, sheet: str, higher_rank: int
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix("A1", [["Rank"], [2], [1]])
    workbook.add_worksheet("Calc")
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    spec = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey("Rank")])
    workbook.worksheet(sheet).write_matrix("A2", [[3]])
    before = table_parts(workbook.to_bytes()) if serialize_first else None

    # Act / Assert
    with pytest.raises(ValueError, match=r"^add_table: Report!A1:A3: .*commit\(\)"):
        report.add_table("A1:A3", spec)

    # Assert
    assert report.tables() == []
    assert report.cell("A2").number == higher_rank
    assert report.cell("A3").number == 1
    assert workbook.worksheet(sheet).cell("A2").number == 3
    if before is not None:
        assert table_parts(workbook.to_bytes()) == before

    # Act
    workbook.commit()
    report.add_table("A1:A3", spec)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved)

    # Assert
    for current in report, restored.worksheet("Report"):
        assert [table.spec.range for table in current.tables()] == ["A1:A3"]
        assert current.cell("A2").number == 1
        assert current.cell("A3").number == higher_rank
    xml = ElementTree.fromstring(table_parts(saved)["xl/worksheets/sheet1.xml"])
    assert xml.findtext(".//{*}c[@r='A2']/{*}v") == "1"
    assert xml.findtext(".//{*}c[@r='A3']/{*}v") == str(higher_rank)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_add_table_sorts_body_with_totals_on_last_row(opened: bool) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.write_matrix("B1048573", [[2], [1]])
    workbook.commit()
    spec = ruxcel.TableSpec(
        headers=["Count"],
        totals={"Count": "sum"},
        sort_by=[ruxcel.SortKey("Count")],
    )

    # Act
    table = sheet.add_table("B1048573:B1048574", spec)

    # Assert
    assert table.top_left.value == "Count"
    assert sheet.cell("B1048574").number == 1
    assert sheet.cell("B1048575").number == 2
    workbook.commit()
    data = workbook.to_bytes()
    parts = table_parts(data)
    table_xml = ElementTree.fromstring(parts["xl/tables/table2.xml"])
    assert table_xml.get("ref") == "B1048573:B1048576"
    cells = _xml_values_formats_and_bold(data)
    assert cells["B1048574"][0] == "1"
    assert cells["B1048575"][0] == "2"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_add_table_rejects_shift_past_last_row(opened: bool) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    sheet.write_matrix(
        "D1048574",
        [[1]],
        table=ruxcel.TableSpec(headers=["Value"], name="Totals", totals={"Value": "sum"}),
    )
    sheet.write("A1", number=11)
    workbook.commit()
    before = table_parts(workbook.to_bytes())

    # Act
    with pytest.raises(ValueError, match=r"worksheet bounds") as error:
        sheet.add_table("A1:A1", ruxcel.TableSpec(headers=["Name"]))
    workbook.commit()
    saved = workbook.to_bytes()
    parts = table_parts(saved)

    # Assert
    assert str(error.value) == "add_table: Report!A1:A1: insertion exceeds worksheet bounds"
    assert parts == before
    assert ElementTree.fromstring(parts["xl/tables/table2.xml"]).get("ref") == "D1048574:D1048576"
    cells = _xml_values_formats_and_bold(saved)
    assert cells["A1"][0] == "11"
    assert cells["D1048575"][0] == "1"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("code", ["0.00", "General", '0.000 "a&b"', None])
def test_table_column_format_is_independent_of_direct_style(opened: bool, code: str | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    formats = {"Sum": code} if code is not None else {}
    table = sheet.write_matrix(
        "B2",
        [["Name", "Sum"], ["X", 5]],
        table=ruxcel.TableSpec(name="Items", header_first_row=True, column_formats=formats),
    )
    workbook.commit()
    assert sheet.cell("C3").style.number_format == (code or "General")

    # Act
    if code == "0.00":
        sheet.range("C3:C3").clear()
    else:
        sheet.cell("C3").patch_style(ruxcel.Style(number_format="0%"))
    data = workbook.to_bytes()
    repeated = workbook.to_bytes()

    # Assert
    assert table.spec.column_formats == formats
    for saved in data, repeated, ruxcel.Workbook.open_edit_bytes(data).to_bytes():
        assert_package_relationships(saved)
        restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
        assert restored.table("Items").spec.column_formats == formats
        if code == "0.00":
            assert restored.cell("C3").type is ruxcel.CellType.EMPTY
            assert restored.cell("C3").style.number_format == "General"
        else:
            assert restored.cell("C3").style.number_format == "0%"
        with ZipFile(BytesIO(saved)) as archive:
            definition = ElementTree.fromstring(archive.read("xl/tables/table1.xml"))
            styles = ElementTree.fromstring(archive.read(_assert_styles_part(archive)))
        name, amount = definition.findall("{*}tableColumns/{*}tableColumn")
        assert "dataDxfId" not in name.attrib
        if code is None:
            assert "dataDxfId" not in amount.attrib
        else:
            dxfs = styles.findall("{*}dxfs/{*}dxf")
            (number,) = dxfs[int(amount.attrib["dataDxfId"])].findall("{*}numFmt")
            assert number.attrib["formatCode"] == code
            format_id = number.attrib["numFmtId"]
            if code == "General":
                assert format_id == "0"
            elif format_id == "2":
                assert code == "0.00"
            else:
                custom = styles.find(f"{{*}}numFmts/{{*}}numFmt[@numFmtId='{format_id}']")
                assert custom is not None
                assert custom.get("formatCode") == code


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("code", "encoded"),
    [
        ('0 "ab\x01cd"', '0 "ab_x0001_cd"'),
        ('0 "_x0041_"', '0 "_x005F_x0041_"'),
    ],
    ids=["control", "literal"],
)
def test_table_column_format_and_direct_style_escape_excel_text(
    opened: bool, code: str, encoded: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    sheet.write_matrix(
        "A1",
        [["Sum"], [2]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items", column_formats={"Sum": code}),
    )
    sheet.write("C2", number=4, style=ruxcel.Style(number_format=f"0.{code}"))
    workbook.commit()

    # Act
    sheet.cell("A2").clear()
    saved = workbook.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        styles = ElementTree.fromstring(archive.read("xl/styles.xml"))
    (dxf,) = styles.findall("{*}dxfs/{*}dxf/{*}numFmt")
    assert dxf.get("formatCode") == encoded
    assert _xml_values_formats_and_bold(saved)["C2"] == ("4", f"0.{encoded}", False)
    codes = {item.get("formatCode") for item in styles.findall("{*}numFmts/{*}numFmt")}
    assert {encoded, f"0.{encoded}"} <= codes
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table("Items").spec.column_formats == {"Sum": code}
    assert restored.cell("A2").type is ruxcel.CellType.EMPTY
    assert restored.cell("A2").style.number_format == "General"
    assert restored.cell("C2").style.number_format == f"0.{code}"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_table_column_format_applies_only_to_changed_body_cells(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "C3",
        [["Units", "Amount"], [2, 5]],
        table=ruxcel.TableSpec(
            name="Items",
            header_first_row=True,
            column_formats={"Units": "0", "Amount": "0.00"},
            totals={"Amount": "sum"},
        ),
    )
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    sheet.cell("D4").clear()
    sheet.cell("C4").patch_style(ruxcel.Style(number_format="0%", font=ruxcel.Font(bold=True)))
    spec = table.spec
    spec.style = "TableStyleMedium4"

    # Act
    table.apply_spec(spec)
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert_package_relationships(saved)
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Items").spec.column_formats == {"Units": "0", "Amount": "0.00"}
        assert current.cell("C4").style.number_format == "0%"
        assert _cell_font(current.cell("C4")).bold
        assert current.cell("D4").type is ruxcel.CellType.EMPTY
        assert current.cell("D4").style.number_format == "General"
        assert current.cell("D5").style.number_format == "General"
        assert current.cell("D5").formula.expression == "=SUBTOTAL(109,[Amount])"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_table_column_format_follows_sorted_rows_after_resize(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1",
        [["Qty", "Sum"], [2, 3]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items", column_formats={"Sum": "0.00"}),
    )
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    sheet.cell("B2").patch_style(ruxcel.Style(number_format="0%", font=ruxcel.Font(bold=True)))
    sheet.write_matrix("A3", [[1, 8]])
    workbook.commit()
    table = sheet.table("Items")
    spec = table.spec
    spec.range = "A1:B3"
    spec.sort_by = [ruxcel.SortKey("Qty")]

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    assert_package_relationships(saved)
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Items").spec.column_formats == {"Sum": "0.00"}
        assert current.cell("B2").number == 8
        assert current.cell("B2").style.number_format == "0.00"
        assert current.cell("B3").number == 3
        assert current.cell("B3").style.number_format == "0%"
        assert _cell_font(current.cell("B3")).bold
    cells = _xml_values_formats_and_bold(saved)
    assert cells["B2"] == ("8", "0.00", False)
    assert cells["B3"] == ("3", "0%", True)


@pytest.mark.parametrize("dxf_id", ["", "invalid", "-1", "0", "4294967296"])
def test_table_column_format_rejects_invalid_dxf_reference(dxf_id: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1",
        [["Qty", "Sum"], [2, 3]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items"),
    )
    source = replace_zip_part(
        workbook.to_bytes(),
        "xl/tables/table1.xml",
        lambda xml: xml.replace('name="Qty"', f'name="Qty" dataDxfId="{dxf_id}"'),
    )
    source = replace_zip_part(
        source, "xl/styles.xml", lambda xml: xml.replace('<dxfs count="0"/>', '<dxfs count="1"/>')
    )

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: .*Items.*dataDxfId"):
        ruxcel.Workbook.open_read_bytes(source)
    with pytest.raises(OSError, match=r"^open_edit: .*Items.*dataDxfId"):
        ruxcel.Workbook.open_edit_bytes(source)


@pytest.mark.parametrize("code", [None, '0.000 "USD"'], ids=["remove", "replace"])
def test_table_column_format_edit_preserves_shared_dxf(code: str | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    for cell, name in (("A1", "Items"), ("D1", "Costs")):
        sheet.write_matrix(
            cell,
            [["Qty", "Sum"], [2, 5]],
            table=ruxcel.TableSpec(header_first_row=True, name=name),
        )
    styles_path = "xl/custom/formats.xml"
    source = _rename_styles_part(workbook.to_bytes(), styles_path)
    source = replace_zip_part(
        source,
        styles_path,
        lambda xml: xml.replace(
            '<dxfs count="0"/>',
            '<dxfs count="3"><dxf/><dxf xmlns:x="urn:source" x:keep="yes"><font><b/></font>'
            '<numFmt numFmtId="2" formatCode="0.00" x:label="USD"/>'
            '<alignment wrapText="1"/></dxf>'
            "<dxf><font><i/></font></dxf></dxfs>",
        ),
    )
    for path in "xl/tables/table1.xml", "xl/tables/table2.xml":
        source = replace_zip_part(
            source,
            path,
            lambda xml: xml.replace('name="Qty"', 'dataDxfId="2" name="Qty"').replace(
                'name="Sum"', 'uniqueName="key" name="Sum" headerRowDxfId="0" dataDxfId="1"'
            ),
        )
    edited = ruxcel.Workbook.open_edit_bytes(source)
    report = edited.worksheet("Report")
    table = report.table("Items")
    assert table.spec.column_formats == {"Sum": "0.00"}
    assert report.cell("B2").style.number_format == "General"
    spec = table.spec
    spec.column_formats = {} if code is None else {"Sum": code}

    # Act
    table.apply_spec(spec)
    edited.commit()
    saved = edited.to_bytes()

    # Assert
    for data in saved, edited.to_bytes(), ruxcel.Workbook.open_edit_bytes(saved).to_bytes():
        assert_package_relationships(data)
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        assert restored.table("Items").spec.column_formats == spec.column_formats
        assert restored.cell("B2").style.number_format == (code or "General")
        assert restored.table("Costs").spec.column_formats == {"Sum": "0.00"}
        assert restored.cell("E2").style.number_format == "General"
        with ZipFile(BytesIO(data)) as archive, ZipFile(BytesIO(source)) as original:
            assert _assert_styles_part(archive) == styles_path
            other = "xl/tables/table2.xml"
            assert archive.read(other) == original.read(other)
            definition = ElementTree.fromstring(archive.read("xl/tables/table1.xml"))
            styles = ElementTree.fromstring(archive.read(styles_path))
        qty, amount = definition.findall("{*}tableColumns/{*}tableColumn")
        assert qty.get("dataDxfId") == "2"
        assert amount.get("uniqueName") == "key"
        assert amount.get("headerRowDxfId") == "0"
        dxfs = styles.findall("{*}dxfs/{*}dxf")
        (original_format,) = dxfs[1].findall("{*}numFmt")
        assert original_format.get("formatCode") == "0.00"
        updated = dxfs[int(amount.attrib["dataDxfId"])]
        assert updated.get("{urn:source}keep") == "yes"
        assert updated.find("{*}font/{*}b") is not None
        (alignment,) = updated.findall("{*}alignment")
        assert alignment.get("wrapText") == "1"
        if code is None:
            assert updated.find("{*}numFmt") is None
        else:
            (number,) = updated.findall("{*}numFmt")
            assert number.get("formatCode") == code
            assert number.get("{urn:source}label") == "USD"


@pytest.mark.parametrize(
    ("anchor", "width", "target", "headers"),
    [
        ("A1", 2, "A1:C2", ["Units", "Amount", "Price"]),
        ("A1", 3, "A1:B2", ["Units", "Amount"]),
        ("A1", 3, "B1:C2", ["Amount", "Price"]),
        ("B1", 2, "A1:C2", ["Label", "Units", "Amount"]),
    ],
)
def test_table_column_format_resize_keeps_column_metadata(
    anchor: str, width: int, target: str, headers: list[str]
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        anchor,
        [["Units", "Amount", "Price"][:width], [2, 5, 6][:width]],
        table=ruxcel.TableSpec(
            name="Items",
            header_first_row=True,
            column_formats={"Units": "0", "Amount": "0.00"},
        ),
    )
    part = "xl/tables/table1.xml"

    def preserve_attributes(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        amount = root.findall("{*}tableColumns/{*}tableColumn")[1]
        amount.set("id", "3" if width == 2 else "17")
        amount.set("uniqueName", "Price in USD")
        ElementTree.SubElement(amount, amount.tag.replace("tableColumn", "extLst"))
        return ElementTree.tostring(root, encoding="unicode")

    original = replace_zip_part(workbook.to_bytes(), part, preserve_attributes)
    edited = ruxcel.Workbook.open_edit_bytes(original)
    report = edited.worksheet("Report")
    table = report.table("Items")
    spec = table.spec
    spec.headers = headers
    spec.range = target
    spec.column_formats = {
        key: code for key, code in {"Units": "0", "Price": "General"}.items() if key in headers
    }

    # Act
    table.apply_spec(spec)
    saved = edited.to_bytes()

    # Assert
    assert_package_relationships(saved)
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table("Items").spec.column_formats == spec.column_formats
    assert restored.cell("A2" if anchor == "A1" else "B2").style.number_format == "0"
    assert restored.cell("B2" if anchor == "A1" else "C2").style.number_format == "General"
    with ZipFile(BytesIO(saved)) as archive:
        definition = ElementTree.fromstring(archive.read(part))
    columns = definition.findall("{*}tableColumns/{*}tableColumn")
    assert [column.get("name") for column in columns] == headers
    assert len({column.attrib["id"] for column in columns}) == len(headers)
    amount = columns[headers.index("Amount")]
    assert amount.get("id") == ("3" if width == 2 else "17")
    assert amount.get("uniqueName") == "Price in USD"
    assert amount.find("{*}extLst") is not None
    assert "dataDxfId" not in amount.attrib


def test_table_column_format_expansion_uses_container_namespace() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1", [["Qty"], [2]], table=ruxcel.TableSpec(header_first_row=True, name="Items")
    )
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    part = "xl/tables/table1.xml"

    def prefix_columns(xml: str) -> str:
        return (
            xml.replace("<tableColumns ", f'<m:tableColumns xmlns:m="{namespace}" xmlns="" ')
            .replace("<tableColumn ", "<m:tableColumn ")
            .replace("</tableColumns>", "</m:tableColumns>")
        )

    source = replace_zip_part(workbook.to_bytes(), part, prefix_columns)
    edited = ruxcel.Workbook.open_edit_bytes(source)
    table = edited.worksheet("Report").table("Items")
    spec = table.spec
    spec.headers = ["Qty", "Sum"]
    spec.range = "A1:B2"
    spec.column_formats = {"Sum": "0.00"}

    # Act
    table.apply_spec(spec)
    saved = edited.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        definition = ElementTree.fromstring(archive.read(part))
    columns = definition.findall("m:tableColumns/m:tableColumn", {"m": namespace})
    assert [column.get("name") for column in columns] == ["Qty", "Sum"]
    assert "dataDxfId" in columns[1].attrib
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report").table("Items")
    assert restored.spec.headers == ["Qty", "Sum"]
    assert restored.spec.column_formats == {"Sum": "0.00"}


@pytest.mark.parametrize("code", ["General", "0.00"])
def test_table_column_format_creates_missing_styles_part(code: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_without_styles_part())
    sheet = workbook.worksheet("Sales")
    table = sheet.write_matrix(
        "C1",
        [["Sum"], [5]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items", column_formats={"Sum": code}),
    )
    workbook.commit()

    # Act
    if code == "0.00":
        sheet.cell("C2").clear()
    data = workbook.to_bytes()

    # Assert
    assert table.spec.column_formats == {"Sum": code}
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        styles = ElementTree.fromstring(archive.read(_assert_styles_part(archive)))
        definition = ElementTree.fromstring(archive.read("xl/tables/table1.xml"))
    (column,) = definition.findall("{*}tableColumns/{*}tableColumn")
    (dxf,) = styles.findall("{*}dxfs/{*}dxf")
    assert column.get("dataDxfId") == "0"
    (number,) = dxf.findall("{*}numFmt")
    assert number.get("formatCode") == code
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Sales")
    assert restored.table("Items").spec.column_formats == {"Sum": code}
    assert restored.cell("C2").style.number_format == "General"


@pytest.mark.parametrize("formats", [{}, {"Sales": "0%"}], ids=["remove", "change"])
def test_pivot_source_column_format_is_independent_of_direct_style(formats: dict[str, str]) -> None:
    # Arrange
    package = replace_zip_part(
        _sales_pivot_package(),
        "xl/styles.xml",
        lambda xml: xml.replace(
            '<dxfs count="0"/>',
            '<dxfs count="1"><dxf><numFmt numFmtId="2" formatCode="0.00"/></dxf></dxfs>',
        ),
    )
    package = replace_zip_part(
        package,
        "xl/tables/table1.xml",
        lambda xml: xml.replace("<tableColumn ", '<tableColumn dataDxfId="0" '),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(package)
    report = workbook.worksheet("Report")
    report.cell("A2").patch_style(ruxcel.Style(number_format="0%"))
    table = report.table("Sales")
    spec = table.spec
    spec.column_formats = formats
    spec.name = "Changed"

    # Act / Assert
    with pytest.raises(ValueError, match="Pivot source"):
        table.apply_spec(spec)

    # Assert
    data = workbook.to_bytes()
    _assert_sales_pivot(data, "Sales")
    for current in report, ruxcel.Workbook.open_read_bytes(data).worksheet("Report"):
        assert current.table("Sales").spec.column_formats == {"Sales": "0.00"}
        assert current.cell("A2").style.number_format == "0%"


def test_removing_table_column_format_keeps_direct_overrides() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "A1", [["Sum"], [2], [4]], table=ruxcel.TableSpec(header_first_row=True, name="Items")
    )
    sheet.cell("A2").patch_style(ruxcel.Style(number_format="0%", font=ruxcel.Font(bold=True)))
    edited = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = edited.worksheet("Report")
    table = report.table("Items")
    spec = table.spec
    spec.column_formats = {"Sum": "0.00"}
    table.apply_spec(spec)
    assert report.cell("A2").style.number_format == "0.00"
    report.cell("A3").patch_style(ruxcel.Style(number_format="0.000"))
    spec.column_formats = {}

    # Act
    table.apply_spec(spec)
    saved = edited.to_bytes()

    # Assert
    assert_package_relationships(saved)
    for current in report, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Items").spec.column_formats == {}
        assert current.cell("A2").style.number_format == "0%"
        assert _cell_font(current.cell("A2")).bold
        assert current.cell("A3").style.number_format == "0.000"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_table_spec_mapping_snapshot(opened: bool) -> None:
    # Arrange
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    totals = {"Amount": "sum"}
    formats = UserDict({"Amount": "0.00"})

    # Act
    spec = ruxcel.TableSpec(
        name="Sales", headers=["Amount"], totals=MappingProxyType(totals), column_formats=formats
    )
    totals.clear()
    formats.clear()
    table = sheet.write_matrix("A1", [[3]], table=spec)
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    for snapshot in spec, table.spec, restored.table("Sales").spec:
        assert snapshot.totals == {"Amount": "sum"}
        assert snapshot.column_formats == {"Amount": "0.00"}
    definition = ElementTree.fromstring(table_parts(saved)["xl/tables/table2.xml"])
    amount = definition.find(".//{*}tableColumn[@name='Amount']")
    assert amount is not None
    assert amount.get("totalsRowFunction") == "sum"
    assert _xml_values_formats_and_bold(saved)["A2"] == ("3", "0.00", False)


def test_table_spec_mapping_rejects_pairs() -> None:
    # Arrange
    spec = ruxcel.TableSpec(totals={"Amount": "sum"}, column_formats={"Amount": "0.00"})
    totals = [("Amount", "max")]
    formats = [("Amount", "0%")]

    # Act / Assert
    with pytest.raises(TypeError, match=r"TableSpec.*totals"):
        ruxcel.TableSpec(totals=totals)  # type: ignore[arg-type]  # list of pairs
    with pytest.raises(TypeError, match=r"TableSpec.*column_formats"):
        ruxcel.TableSpec(column_formats=formats)  # type: ignore[arg-type]  # list of pairs
    with pytest.raises(TypeError, match=r"TableSpec.*totals"):
        spec.totals = totals  # type: ignore[assignment]  # list of pairs
    with pytest.raises(TypeError, match=r"TableSpec.*column_formats"):
        spec.column_formats = formats  # type: ignore[assignment]  # list of pairs
    assert spec.totals == {"Amount": "sum"}
    assert spec.column_formats == {"Amount": "0.00"}


def test_table_spec_mapping_setters_preserve_snapshot_on_error() -> None:
    # Arrange
    workbook = _workbook_with_table_totals(opened=True)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Items")
    spec = table.spec
    spec.column_formats = {"Sum": "0%"}
    totals = UserDict({"Sum": "max"})
    formats = {"Sum": "0.00"}

    # Act / Assert
    with pytest.raises(TypeError, match=r"TableSpec.*totals"):
        spec.totals = UserDict({"Sum": "max", "Qty": 3})  # type: ignore[dict-item]  # int value
    with pytest.raises(ValueError, match="totals"):
        spec.totals = MappingProxyType({})
    with pytest.raises(TypeError, match=r"TableSpec.*column_formats"):
        spec.column_formats = MappingProxyType(
            {"Sum": "0.00", 1: "0%"}  # type: ignore[dict-item]  # int key
        )
    assert spec.totals == {"Sum": "sum"}
    assert spec.column_formats == {"Sum": "0%"}

    # Act
    spec.totals = totals
    spec.column_formats = MappingProxyType(formats)
    totals.clear()
    formats.clear()
    original = table.spec
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    assert original.totals == {"Sum": "sum"}
    assert original.column_formats == {}
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Items").spec.totals == {"Sum": "max"}
        assert current.table("Items").spec.column_formats == {"Sum": "0.00"}
    definition = ElementTree.fromstring(table_parts(saved)["xl/tables/table1.xml"])
    assert definition.find(".//{*}tableColumn[@name='Sum'][@totalsRowFunction='max']") is not None


def test_excel_table_column_formats_round_trip() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    table = worksheet.write_matrix(
        "A1",
        [["Item", "Amount"], ["Books", 3]],
        table=ruxcel.TableSpec(
            header_first_row=True,
            name="Sales",
            column_formats={"Amount": "0.00"},
        ),
    )

    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    assert worksheet.cell("B2").style.number_format == "0.00"
    assert restored.table("Sales").spec.column_formats == {"Amount": "0.00"}

    # Act
    spec = table.spec
    spec.column_formats = {}
    table.apply_spec(spec)

    # Assert
    assert worksheet.cell("B2").style.number_format == "General"

    # Arrange
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match="column_formats"):
        worksheet.add_table(
            "D1:D1",
            ruxcel.TableSpec(headers=["Value"], column_formats={"Missing": "0.00"}),
        )


def test_open_edit_adds_excel_table() -> None:
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write_matrix(
        "A1",
        [["Name", "Count"], ["Ada", 1], ["Lin", 2]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    worksheet.write_matrix("A4", [["Max", 3]])
    other = source.add_worksheet("Other")
    other.write_matrix("A1", [["Name", "Count"], ["Ada", 1]])
    package = BytesIO()
    with ZipFile(BytesIO(source.to_bytes())) as archive, ZipFile(package, "w") as target:
        for name in archive.namelist():
            contents = archive.read(name)
            if name == "xl/tables/table1.xml":
                contents = contents.replace(b'id="1"', b'id="2"')
            target.writestr(name, contents)
    source_bytes = package.getvalue()

    no_op = ruxcel.Workbook.open_edit_bytes(source_bytes).to_bytes()
    with ZipFile(BytesIO(source_bytes)) as source_archive, ZipFile(BytesIO(no_op)) as no_op_archive:
        assert no_op_archive.read("xl/tables/table1.xml") == source_archive.read(
            "xl/tables/table1.xml"
        )

    edited = ruxcel.Workbook.open_edit_bytes(source_bytes)
    table = edited.worksheet("Report").table("Sales")
    spec = table.spec
    spec.headers = ["Employee", "Total"]
    spec.name = "Staff"
    spec.range = "A1:B4"
    spec.style = "TableStyleMedium4"
    spec.totals = {"Total": "sum"}
    table.apply_spec(spec)
    edited.worksheet("Other").write("C1", link="https://example.com")
    edited.worksheet("Other").add_table(
        "A1:B2", ruxcel.TableSpec(header_first_row=True, name="People")
    )
    result = edited.to_bytes()
    repeated = edited.to_bytes()

    with ZipFile(BytesIO(result)) as archive:
        assert {"xl/tables/table1.xml", "xl/tables/table2.xml"} <= set(archive.namelist())
        assert b'Target="../tables/table1.xml"' in archive.read(
            "xl/worksheets/_rels/sheet1.xml.rels"
        )
        assert b'PartName="/xl/tables/table2.xml"' in archive.read("[Content_Types].xml")
        table_xml = archive.read("xl/tables/table1.xml")
        added_table_xml = archive.read("xl/tables/table2.xml")
    assert b'name="Staff"' in table_xml
    assert b'ref="A1:B5"' in table_xml
    assert b'totalsRowShown="1"' in table_xml
    assert b'name="TableStyleMedium4"' in table_xml
    assert b'id="1"' in added_table_xml
    assert_package_relationships(result)
    restored = ruxcel.Workbook.open_read_bytes(result)
    assert restored.worksheet("Report").table("Staff").spec.headers == ["Employee", "Total"]
    assert restored.worksheet("Report").cell("A1").value == "Employee"
    assert restored.worksheet("Other").table("People").name == "People"
    assert ZipFile(BytesIO(repeated)).namelist().count("xl/tables/table2.xml") == 1


def test_excel_table_delete_removes_opened_table_and_data() -> None:
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write_matrix(
        "A1",
        [["Name", "Count"], ["Ada", 1]],
        table=ruxcel.TableSpec(header_first_row=True, name="People"),
    )
    worksheet.write("D1", text="kept")

    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    edited.worksheet("Report").table("People").delete()
    result = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

    assert restored.tables() == []
    assert restored.cell("A1").value == ""
    assert restored.cell("B2").value == ""
    assert restored.cell("D1").value == "kept"
    with ZipFile(BytesIO(result)) as archive:
        assert "xl/tables/table1.xml" not in archive.namelist()
        assert b"tablePart" not in archive.read("xl/worksheets/sheet1.xml")
        assert b"/table" not in archive.read("xl/worksheets/_rels/sheet1.xml.rels")
        assert b"/xl/tables/table1.xml" not in archive.read("[Content_Types].xml")
    assert_package_relationships(result)


_REPORT_RELS = "xl/worksheets/_rels/sheet1.xml.rels"
_TABLE_REL_TYPE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/table"
_TABLE_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.table+xml"


def _report_with_orders_and_units() -> bytes:
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    for column, name, value in (("G", "Orders", 12), ("I", "Units", 34)):
        report.write_matrix(
            f"{column}1",
            [["Qty"], [value]],
            table=ruxcel.TableSpec(header_first_row=True, name=name),
        )
    return source.to_bytes()


@pytest.mark.parametrize(
    ("original", "replacement"),
    [
        ('Id="rId1"', 'Id="rId1" TargetMode="External"'),
        ('Id="rId1"', 'Id="unreferenced"'),
        ('Target="../tables/table1.xml"', ""),
        (f'Type="{_TABLE_REL_TYPE}"', ""),
        (
            _TABLE_REL_TYPE,
            "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        ),
    ],
    ids=["external", "missing-id", "missing-target", "missing-type", "wrong-type"],
)
def test_excel_table_rejects_invalid_relationship(original: str, replacement: str) -> None:
    # Arrange
    data = replace_zip_part(
        _report_with_orders_and_units(),
        _REPORT_RELS,
        lambda xml: xml.replace(original, replacement, 1),
    )

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: .*table relationship rId1"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=r"^open_edit: .*table relationship rId1"):
        ruxcel.Workbook.open_edit_bytes(data)


@pytest.mark.parametrize(
    ("deleted", "part", "original", "replacement"),
    [
        ("Orders", _REPORT_RELS, 'Id="rId1"', "Id='rId1'"),
        ("Orders", _REPORT_RELS, 'Target="../tables/table1.xml"', "Target='/xl/tables/table1.xml'"),
        (
            "Orders",
            _REPORT_RELS,
            f'Id="rId1" Type="{_TABLE_REL_TYPE}"',
            f'Type="{_TABLE_REL_TYPE}" Id="rId1"',
        ),
        ("Units", _REPORT_RELS, '<Relationship Id="rId2"', '<Relationship\nId="rId2"'),
        (
            "Units",
            _REPORT_RELS,
            '<Relationship Id="rId2"',
            (
                '<p:Relationship xmlns:p="http://schemas.openxmlformats.org/package/2006/relationships"'
                ' Id="rId2"'
            ),
        ),
        (
            "Orders",
            "[Content_Types].xml",
            'PartName="/xl/tables/table1.xml"',
            "PartName='/xl/tables/table1.xml'",
        ),
        (
            "Orders",
            "[Content_Types].xml",
            f'PartName="/xl/tables/table1.xml" ContentType="{_TABLE_MIME}"/>',
            f'PartName="/xl/tables/table1.xml" ContentType="{_TABLE_MIME}"></Override>',
        ),
    ],
    ids=["quoted-id", "absolute-target", "reordered", "newline", "prefix", "override", "end-tag"],
)
def test_excel_table_delete_cleans_package(
    deleted: str,
    part: str,
    original: str,
    replacement: str,
) -> None:
    # Arrange
    data = replace_zip_part(
        _report_with_orders_and_units(),
        part,
        lambda xml: xml.replace(original, replacement),
    )
    edit = ruxcel.Workbook.open_edit_bytes(data)
    kept, index, address, number = (
        ("Units", 2, "I2", 34) if deleted == "Orders" else ("Orders", 1, "G2", 12)
    )
    table_path = f"xl/tables/table{index}.xml"
    relationship = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"

    # Act
    edit.worksheet("Report").table(deleted).delete()
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    with ZipFile(BytesIO(data)) as archive:
        assert replacement.encode() in archive.read(part)
    for output in (saved, repeated):
        assert_package_relationships(output)
        sheet = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        assert [table.name for table in sheet.tables()] == [kept]
        assert sheet.cell(address).number == number
        with ZipFile(BytesIO(output)) as archive:
            assert [n for n in archive.namelist() if n.startswith("xl/tables/")] == [table_path]
            root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            (parts,) = root.findall("{*}tableParts")
            assert parts.get("count") == "1"
            (reference,) = parts.findall("{*}tablePart")
            assert reference.get(relationship) == f"rId{index}"
            (link,) = ElementTree.fromstring(archive.read(_REPORT_RELS)).findall("{*}Relationship")
            assert link.get("Id") == f"rId{index}"
            assert link.get("Target") == f"../tables/table{index}.xml"
            types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
            assert [
                (item.get("PartName"), item.get("ContentType"))
                for item in types.findall("{*}Override")
                if item.get("PartName", "").startswith("/xl/tables/")
            ] == [(f"/{table_path}", _TABLE_MIME)]


def test_excel_table_delete_frees_part_with_mixed_case_override() -> None:
    # Arrange
    data = replace_zip_part(
        _report_with_orders_and_units(),
        "[Content_Types].xml",
        lambda xml: xml.replace("/xl/tables/table1.xml", "/xl/tables/TABLE1.xml"),
    )
    edit = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edit.worksheet("Report").table("Orders").delete()
    deleted = edit.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(deleted)
    reopened.worksheet("Report").write_matrix(
        "K1",
        [["Qty"], [56]],
        table=ruxcel.TableSpec(header_first_row=True, name="Stock"),
    )
    added = reopened.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(added).to_bytes()

    # Assert
    with ZipFile(BytesIO(data)) as archive:
        assert b"/xl/tables/TABLE1.xml" in archive.read("[Content_Types].xml")
    assert_package_relationships(deleted)
    with ZipFile(BytesIO(deleted)) as archive:
        types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
        assert [
            item.get("PartName") for item in types if item.get("ContentType") == _TABLE_MIME
        ] == ["/xl/tables/table2.xml"]
    for output in (added, repeated):
        assert_package_relationships(output)
        sheet = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        assert {table.name for table in sheet.tables()} == {"Units", "Stock"}
        assert sheet.cell("I2").number == 34
        assert sheet.cell("K2").number == 56


def test_excel_table_delete_keeps_external_link_with_same_target() -> None:
    # Arrange
    text = '<tablePart r:id="rId1"/>'
    source = ruxcel.Workbook.open_edit_bytes(_orders_table_with_cdata(text))
    source.worksheet("Report").write("K1", link="../tables/table1.xml")
    edit = ruxcel.Workbook.open_edit_bytes(source.to_bytes())

    # Act
    edit.worksheet("Report").table("Orders").delete()
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (saved, repeated):
        root, sheet = _assert_cdata_formula(output, text)
        assert root.find("{*}tableParts") is None
        assert sheet.tables() == []
        with ZipFile(BytesIO(output)) as archive:
            assert "xl/tables/table1.xml" not in archive.namelist()
            rels = ElementTree.fromstring(archive.read(_REPORT_RELS))
            (link,) = rels.findall("{*}Relationship")
            assert link.get("TargetMode") == "External"
            assert link.get("Target") == "../tables/table1.xml"
        assert sheet.cell("K1").link.url == "../tables/table1.xml"


def _assert_deleted_table(table: ruxcel.ExcelTable) -> None:
    with pytest.raises(ValueError, match=r"ExcelTable.delete"):
        table.delete()
    with pytest.raises(ValueError, match=r"ExcelTable.name"):
        _ = table.name
    with pytest.raises(ValueError, match=r"ExcelTable.spec"):
        _ = table.spec
    with pytest.raises(ValueError, match=r"ExcelTable.top_left"):
        _ = table.top_left
    with pytest.raises(ValueError, match=r"ExcelTable.apply_spec"):
        table.apply_spec(ruxcel.TableSpec(name="Unexpected"))


def _assert_stock_table_package(data: bytes, opened: bool) -> None:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        (part,) = [name for name in archive.namelist() if name.startswith("xl/tables/")]
        table = ElementTree.fromstring(archive.read(part))
        worksheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
        types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
        styles = ElementTree.fromstring(archive.read("xl/styles.xml"))

    if opened:
        assert part == "xl/tables/table2.xml"
        assert table.get("id") == "2"
    assert table.get("displayName") == "Stock"
    assert table.get("ref") == "C1:C2"
    style = table.find("{*}tableStyleInfo")
    assert style is not None
    assert style.get("name") == "TableStyleMedium4"
    (override,) = [item for item in types if item.get("PartName", "").startswith("/xl/tables/")]
    assert override.attrib["PartName"] == f"/{part}"
    assert override.attrib["ContentType"].endswith(".table+xml")

    parts = worksheet.find("{*}tableParts")
    assert parts is not None
    assert parts.get("count") == "1"
    (reference,) = parts
    (relationship,) = [item for item in relationships if item.attrib["Type"].endswith("/table")]
    id_attribute = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    assert reference.attrib[id_attribute] == relationship.attrib["Id"]
    assert normpath(f"xl/worksheets/{relationship.attrib['Target']}") == part

    cell = worksheet.find(".//{*}c[@r='C2']")
    assert cell is not None
    assert cell.findtext("{*}v") == "42"
    cell_style = styles.findall("{*}cellXfs/{*}xf")[int(cell.attrib["s"])]
    font = styles.findall("{*}fonts/{*}font")[int(cell_style.attrib["fontId"])]
    assert font.find("{*}b") is not None


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_delete_preserves_neighbor(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    first = sheet.write_matrix(
        "A1",
        [["Item"], ["Books"]],
        table=ruxcel.TableSpec(header_first_row=True, name="First"),
    )
    second = sheet.write_matrix(
        "C1",
        [["Units"], [42]],
        table=ruxcel.TableSpec(header_first_row=True, name="Second", style="TableStyleMedium4"),
    )
    sheet.cell("C2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
        first, second = sheet.table("First"), sheet.table("Second")
    alias = next(table for table in sheet.tables() if table.name == "Second")

    # Act
    first.delete()

    # Assert
    assert second.name == "Second"
    assert second.spec.style == "TableStyleMedium4"
    assert second.top_left.value == "Units"
    _assert_deleted_table(first)
    assert sheet.cell("C2").number == 42

    # Arrange
    renamed = second.spec
    renamed.name = "Stock"

    # Act
    second.apply_spec(renamed)

    # Assert
    assert alias.name == "Stock"
    assert alias.spec.range == "C1:C2"
    assert alias.top_left.value == "Units"

    # Arrange
    updated = alias.spec
    updated.headers = ["Count"]

    # Act
    alias.apply_spec(updated)
    workbook.commit()

    # Assert
    assert second.spec.style == "TableStyleMedium4"

    # Act
    result = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

    # Assert
    assert second.name == "Stock"
    assert second.top_left.value == "Count"
    assert sheet.table("Stock").spec.headers == ["Count"]
    assert [table.name for table in restored.tables()] == ["Stock"]
    assert restored.table("Stock").spec.style == "TableStyleMedium4"
    assert restored.cell("C2").number == 42
    font = restored.cell("C2").style.font
    assert font is not None
    assert font.bold is True
    _assert_stock_table_package(result, opened)

    # Act
    alias.delete()

    # Assert
    _assert_deleted_table(second)
    assert sheet.tables() == []
    assert sheet.cell("C2").value == ""


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize("clear_sheet", [False, True], ids=["delete", "clear"])
def test_excel_table_name_reuse_keeps_old_handles_invalid(opened: bool, clear_sheet: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    spec = ruxcel.TableSpec(header_first_row=True, name="Stock")
    original = sheet.write_matrix("A1", [["Item"], ["Books"]], table=spec)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
        original = sheet.table("Stock")
    alias = sheet.tables()[0]

    # Act
    if clear_sheet:
        sheet.clear()
    else:
        original.delete()

    # Assert
    _assert_deleted_table(original)
    assert sheet.tables() == []

    # Act
    replacement = sheet.write_matrix("A1", [["Count"], [17]], table=spec)

    # Assert
    _assert_deleted_table(alias)
    assert replacement.name == "Stock"
    assert replacement.top_left.value == "Count"
    assert sheet.cell("A2").number == 17

    # Act
    workbook.commit()
    result = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

    # Assert
    assert restored.table("Stock").spec.headers == ["Count"]
    assert restored.cell("A2").number == 17
    assert_package_relationships(result)


def test_open_edit_add_table_inherits_source_style_without_losing_header() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    header = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    report.write("A1", text="Summary", style=header)
    report.write("A2", number=7, style=ruxcel.Style(number_format="0.0000"))
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    sheet = edited.worksheet("Report")

    # Act
    sheet.add_table("A2:A2", ruxcel.TableSpec(headers=["Count"], name="Stats"))
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert restored.table("Stats").top_left.value == "Count"
    assert _number_and_format(restored.cell("A3")) == (7, "0.0000")
    assert_package_relationships(output)
    assert _xml_values_formats_and_bold(output)["A2"][1:] == ("0.000", True)


def test_add_table_with_headers_shifts_existing_table() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write_matrix(
        "A5",
        [["Later", "Value"], ["B", 2]],
        table=ruxcel.TableSpec(header_first_row=True, name="Later"),
    )
    worksheet.write_matrix("A1", [["A", 1]])
    workbook.commit()

    # Act
    worksheet.add_table("A1:B1", ruxcel.TableSpec(headers=["Name", "Count"], name="First"))

    # Assert
    assert worksheet.table("Later").top_left.value == "Later"
    assert worksheet.table("Later").spec.name == "Later"
    assert worksheet.table("Later").spec.range == "A6:B7"


def test_excel_table_apply_spec_sorts_body_atomically() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    table = worksheet.write_matrix(
        "A1",
        [["Rank", "Note"], [2, "first"], [1, "second"], [2, "third"]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    worksheet.write("B2", formula="=1", style=ruxcel.Style(font=ruxcel.Font(bold=True)))
    worksheet.write("B3", link="https://example.com")
    spec = table.spec
    spec.style = "TableStyleDark11"
    spec.totals = {"Rank": "sum"}
    spec.sort_by = [ruxcel.SortKey("Rank")]

    # Act
    workbook.commit()
    table.apply_spec(spec)

    # Assert
    assert worksheet.cell("A2").number == 1
    assert worksheet.cell("B2").link.url == "https://example.com"
    assert worksheet.cell("A3").number == 2
    assert worksheet.cell("B3").formula.expression == "=1"
    font = worksheet.cell("B3").style.font
    assert font is not None
    assert font.bold is True
    assert table.spec.style == "TableStyleDark11"
    assert table.spec.totals == {"Rank": "sum"}
    assert table.spec.range == "A1:B5"

    # Act
    result = workbook.to_bytes()
    workbook.commit()
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    assert table.spec.totals == {"Rank": "sum"}
    assert table.spec.style == "TableStyleDark11"
    assert_package_relationships(result)
    with ZipFile(BytesIO(result)) as archive:
        table_xml = archive.read("xl/tables/table1.xml")
    assert b'totalsRowShown="1"' in table_xml
    assert b'totalsRowCount="1"' in table_xml
    assert b'name="TableStyleDark11"' in table_xml
    saved = restored.table("Sales").spec
    assert saved.style == "TableStyleDark11"
    assert saved.totals == {"Rank": "sum"}
    assert saved.range == "A1:B5"
    assert saved.headers == ["Rank", "Note"]
    assert [restored.cell(f"A{row}").number for row in (2, 3, 4)] == [1, 2, 2]
    assert restored.cell("B2").link.url == "https://example.com"
    assert restored.cell("B3").formula.expression == "=1"
    assert restored.cell("B4").value == "third"
    assert restored.cell("A5").formula.expression == "=SUBTOTAL(109,[Rank])"


def test_excel_table_sort_rejects_formula_key_without_mutation() -> None:
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    table = worksheet.write_matrix(
        "A1",
        [["Rank", "Note"], [1, "first"], [2, "second"]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    worksheet.write("A2", formula="=1")
    spec = table.spec
    spec.sort_by = [ruxcel.SortKey("Rank")]
    workbook.commit()

    with pytest.raises(ValueError, match="Formula, Error, and Link cannot be sort keys"):
        table.apply_spec(spec)
    assert worksheet.cell("A2").formula.expression == "=1"
    assert worksheet.cell("B2").value == "first"
    assert worksheet.cell("A3").number == 2


def _table_formula_source(operation: str) -> bytes:
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_matrix("B1", [["Rank", "V"], [2, ruxcel.Formula("=A2", 100)], [1, 400]])
    report.write("D2", formula=ruxcel.Formula("=B2", 2))
    if operation in ("apply_spec", "delete"):
        report.add_table("B1:C3", ruxcel.TableSpec(header_first_row=True, name="Sales"))
    return source.to_bytes()


def _change_formula_table(sheet: ruxcel.Worksheet, operation: str) -> None:
    keys = [ruxcel.SortKey("Rank")]
    if operation == "delete":
        sheet.table("Sales").delete()
    elif operation == "apply_spec":
        table = sheet.table("Sales")
        spec = table.spec
        spec.sort_by = keys
        table.apply_spec(spec)
    elif operation == "insert_header":
        spec = ruxcel.TableSpec(headers=["Rank", "V"], name="Sales", sort_by=keys)
        sheet.add_table("B2:C3", spec)
    else:
        spec = ruxcel.TableSpec(header_first_row=True, name="Sales", sort_by=keys)
        sheet.add_table("B1:C3", spec)


def _shared_table_formulas(operation: str, expression: str) -> bytes:
    return replace_sheet_xml(
        _table_formula_source(operation),
        lambda xml: xml.replace(
            "<f>A2</f>", f'<f t="shared" ref="C2:D2" si="0">{expression}</f>'
        ).replace("<f>B2</f>", '<f t="shared" si="0"/>'),
    )


@pytest.mark.parametrize("operation", ["add_table", "apply_spec", "delete", "delete_new"])
@pytest.mark.parametrize("read_first", [False, True], ids=["unread", "read"])
def test_table_materializes_shared_formula_across_edge(operation: str, read_first: bool) -> None:
    # Arrange
    data = _shared_table_formulas(operation, "A2")
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    if operation == "delete_new":
        sheet.add_table("B1:C3", ruxcel.TableSpec(header_first_row=True, name="Sales"))
        operation = "delete"
    if read_first:
        assert sheet.cell("D2").formula.expression == "=B2"

    # Act
    _change_formula_table(sheet, operation)
    immediate = sheet.cell("D2").formula
    moved = sheet.cell("C3").formula if operation != "delete" else None
    saved = workbook.to_bytes()
    workbook.commit()
    repeated = workbook.to_bytes()

    # Assert
    assert (immediate.expression, immediate.cached_value) == ("=B2", 2)
    if operation != "delete":
        assert moved is not None
        assert (moved.expression, moved.cached_value) == ("=A2", 100)
    for output in saved, repeated:
        xml = ElementTree.fromstring(_checked_sheet_xml(output))
        assert xml.find(".//{*}f[@t='shared']") is None
        assert_formula_xml(xml, "D2", "B2", "n", "2")
        restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        outside = restored.cell("D2").formula
        assert (outside.expression, outside.cached_value) == ("=B2", 2)
        if operation == "delete":
            assert restored.tables() == []
            assert xml.find(".//{*}c[@r='C2']") is None
            assert restored.cell("C2").type is ruxcel.CellType.EMPTY
        else:
            assert restored.table("Sales").spec.range == "B1:C3"
            assert restored.cell("C2").number == 400
            assert_formula_xml(xml, "C3", "A2", "n", "100")
            inside = restored.cell("C3").formula
            assert (inside.expression, inside.cached_value) == ("=A2", 100)


@pytest.mark.parametrize("operation", ["add_table", "insert_header", "apply_spec", "delete"])
def test_table_rejects_oversized_shared_formula_before_mutation(operation: str) -> None:
    # Arrange
    data = _shared_table_formulas(operation, "1+" * 4095 + "Z1")
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"Report!D2: formula.*8192"):
        _change_formula_table(sheet, operation)

    # Assert
    assert sheet.cell("B2").number == 2
    assert sheet.cell("D2").formula.cached_value == 2
    assert table_parts(workbook.to_bytes()) == table_parts(data)


@pytest.mark.parametrize("operation", ["insert_rows", "add_table"])
def test_insert_rows_rejects_oversized_shared_formula_outside_table(operation: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_matrix("B2", [[2, 4], [1, 8]])
    prefix = "1+" * 4095
    report.write("D2", formula=ruxcel.Formula("=" + prefix + "Z1", 11))
    report.write("E2", formula=ruxcel.Formula("=0", 22))
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<f>", '<f t="shared" ref="D2:E2" si="0">', 1).replace(
            "<f>0</f>", '<f t="shared" si="0"/>'
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    context = "add_table: Report!B2:C3" if operation == "add_table" else "insert_rows"

    # Act / Assert
    if operation == "add_table":
        with pytest.raises(ValueError, match=rf"{context}: Report!E2: formula.*8192"):
            _change_formula_table(sheet, "insert_header")
    else:
        with pytest.raises(ValueError, match=rf"{context}: Report!E2: formula.*8192"):
            sheet.insert_rows(2)

    # Assert
    assert sheet.tables() == []
    assert sheet.cell("B2").number == 2
    assert sheet.cell("B3").number == 1
    assert sheet.cell("E2").formula.cached_value == 22
    assert table_parts(workbook.to_bytes()) == table_parts(data)

    # Act
    sheet.insert_rows(5)
    saved = workbook.to_bytes()

    # Assert
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert xml.find(".//{*}c[@r='D2']/{*}f[@t='shared'][@ref='D2:E2']") is not None
    assert xml.find(".//{*}c[@r='E2']/{*}f[@t='shared'][@si='0']") is not None
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert reopened.cell("E2").formula.expression == "=" + prefix + "AA1"
    assert reopened.cell("E2").formula.cached_value == 22


def test_table_sort_after_header_insert_shifts_shared_formula_once() -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_shared_table_formulas("insert_header", "A2"))
    sheet = workbook.worksheet("Report")

    # Act
    _change_formula_table(sheet, "insert_header")
    saved = workbook.to_bytes()

    # Assert
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert xml.find(".//{*}f[@t='shared']") is None
    assert_formula_xml(xml, "C4", "A3", "n", "100")
    assert_formula_xml(xml, "D3", "B3", "n", "2")
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.table("Sales").spec.range == "B2:C4"
        assert current.cell("C3").number == 400
        assert current.cell("C4").formula.expression == "=A3"
        assert current.cell("D3").formula.expression == "=B3"


def _table_with_grouped_total(kind: str) -> bytes:
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_matrix(
        "B1",
        [["Rank", "V"], [2, 3], [1, 4]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales", totals={"V": "sum"}),
    )
    report.write("D4", formula=ruxcel.Formula("=B4", 2))
    if kind == "shared":
        anchor = '<f t="shared" ref="C4:D4" si="0">A4</f>'
        follower = '<f t="shared" si="0"/>'
    else:
        anchor = '<f t="array" ref="C4:D4">A4</f>'
        follower = ""
    return replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<f>SUBTOTAL(109,[V])</f>", anchor).replace("<f>B4</f>", follower),
    )


@pytest.mark.parametrize("remove", [True, False], ids=["remove", "replace"])
def test_table_apply_spec_materializes_shared_total(remove: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_table_with_grouped_total("shared"))
    sheet = workbook.worksheet("Report")
    table = sheet.table("Sales")
    spec = table.spec
    spec.totals = None if remove else {"V": "average"}
    spec.sort_by = [ruxcel.SortKey("Rank")]

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert xml.find(".//{*}f[@t='shared']") is None
    assert_formula_xml(xml, "D4", "B4", "n", "2")
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.cell("B2").number == 1
        assert current.cell("D4").formula.expression == "=B4"
        if remove:
            assert current.cell("C4").type is ruxcel.CellType.EMPTY
        else:
            assert current.cell("C4").formula.expression == "=SUBTOTAL(101,[V])"


def test_table_rejects_partial_array_in_obsolete_totals_before_sort() -> None:
    # Arrange
    data = _table_with_grouped_total("array")
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Sales")
    spec = table.spec
    spec.totals = None
    spec.sort_by = [ruxcel.SortKey("Rank")]

    # Act / Assert
    with pytest.raises(ValueError, match=r"ExcelTable.apply_spec: Report!B1:C3: .*array formula"):
        table.apply_spec(spec)

    # Assert
    assert table.spec.totals == {"V": "sum"}
    assert sheet.cell("B2").number == 2
    assert table_parts(workbook.to_bytes()) == table_parts(data)


def _table_with_array(operation: str, kind: str, group: str) -> bytes:
    metadata = ' cm="1"' if kind == "spill" else ""
    return replace_sheet_xml(
        _table_formula_source(operation),
        lambda xml: xml.replace(
            '<c r="C2"><f>A2</f>',
            f'<c r="C2"{metadata}><f t="array" ref="{group}">A2</f>',
        ).replace("<f>B2</f>", ""),
    )


@pytest.mark.parametrize("operation", ["add_table", "insert_header", "apply_spec", "delete"])
@pytest.mark.parametrize("kind", ["array", "spill"])
@pytest.mark.parametrize("read_first", [False, True], ids=["unread", "read"])
def test_table_rejects_partial_formula_group(operation: str, kind: str, read_first: bool) -> None:
    # Arrange
    data = _table_with_array(operation, kind, "C2:C4")
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    if read_first:
        assert sheet.cell("C2").formula.expression == "=A2"
    expected_tables = ["Sales"] if operation in ("apply_spec", "delete") else []
    method = "add_table" if operation == "insert_header" else operation
    target = "B2:C3" if operation == "insert_header" else "B1:C3"

    # Act / Assert
    with pytest.raises(ValueError, match=rf"{method}: Report!{target}: .*{kind} formula"):
        _change_formula_table(sheet, operation)

    # Assert
    saved = workbook.to_bytes()
    assert table_parts(saved) == table_parts(data)
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert [table.name for table in current.tables()] == expected_tables
        assert current.cell("B2").number == 2
        assert current.cell("B3").number == 1
        assert current.cell("C2").formula.cached_value == 100
        assert current.cell("C3").number == 400
        assert current.cell("D2").number == 2

    # Act / Assert
    with pytest.raises(ValueError, match=f"{kind} formula"):
        sheet.write("C4", number=4)


@pytest.mark.parametrize("kind", ["array", "spill"])
def test_table_delete_clears_whole_array_or_spill_anchor(kind: str) -> None:
    # Arrange
    group = "C2:D2" if kind == "spill" else "C2:C3"
    data = _table_with_array("delete", kind, group)
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.table("Sales").delete()
    saved = workbook.to_bytes()

    # Assert
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert xml.find(".//{*}f") is None
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.tables() == []
        assert current.cell("C2").type is ruxcel.CellType.EMPTY
        assert current.cell("C3").type is ruxcel.CellType.EMPTY
        if kind == "spill":
            assert current.cell("D2").type is ruxcel.CellType.EMPTY
        else:
            assert current.cell("D2").number == 2

    # Act
    sheet.write("C3", number=3)

    # Assert
    assert sheet.cell("C3").number == 3


@pytest.mark.parametrize("reference", ["D2", "D2:E2"])
def test_table_delete_clears_linked_xml_date_in_spill(reference: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_matrix(
        "B1",
        [["Rank", "V"], [2, ruxcel.Formula("=SEQUENCE(1,2)")], [1, 400]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    report.write("D2", number=99, style=ruxcel.Style(number_format="0.000"))
    report.write("E2", text="Keep")
    links = f'<hyperlinks><hyperlink ref="{reference}" location="Report!A1"/></hyperlinks>'
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: (
            xml.replace('ref="C2"', 'ref="C2:D2"')
            .replace("><v>99</v>", ' t="d"><v>2026-12-17</v>')
            .replace("</sheetData>", "</sheetData>" + links)
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    _assert_xml_date(data, "D2")
    assert sheet.cell("D2").link.url == "Report!A1"

    # Act
    sheet.table("Sales").delete()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.cell("D2").type is ruxcel.CellType.EMPTY
        assert current.cell("D2").style.number_format == "0.000"
        if reference == "D2:E2":
            assert current.cell("E2").link.url == "Report!A1"
            assert current.cell("E2").link.display_text == "Keep"
        else:
            assert current.cell("E2").value == "Keep"
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert xml.find(".//{*}c[@r='D2']/{*}v") is None
    expected = ["E2"] if reference == "D2:E2" else []
    assert [link.get("ref") for link in xml.findall(".//{*}hyperlink")] == expected


def _table_link_source(reference: str, *, existing_table: bool) -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_matrix(
        "A1",
        [
            ["Rank", "Label", "Code"],
            [3, ruxcel.Link("https://example.com", "three"), "z"],
            [1, "one", "a"],
            [2, "two", "b"],
        ],
    )
    sheet.write("D2", text="outside")
    sheet.write("B5", text="below")
    if existing_table:
        sheet.add_table("A1:C4", ruxcel.TableSpec(header_first_row=True, name="Sales"))
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('ref="B2" r:id', f'ref="{reference}" r:id')
    )
    return ruxcel.Workbook.open_edit_bytes(data)


def _assert_table_links(data: bytes, expected: dict[str, str]) -> None:
    parts = table_parts(data)
    root = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    rels = ElementTree.fromstring(parts[_REPORT_RELS])
    links = [rel for rel in rels if rel.attrib["Type"].endswith("/hyperlink")]
    assert all(link.get("TargetMode") == "External" for link in links)
    targets = {link.attrib["Id"]: link.attrib["Target"] for link in links}
    assert sorted(targets.values()) == sorted(set(expected.values()))
    key = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    actual = [
        (tag.attrib["ref"], targets[tag.attrib[key]]) for tag in root.findall(".//{*}hyperlink")
    ]
    assert sorted(actual) == sorted(expected.items())


@pytest.mark.parametrize("operation", ["apply_spec", "add_table", "insert_header"])
@pytest.mark.parametrize(("reference", "key"), [("B2:C2", "Code"), ("B2:B3", "Label")])
def test_table_sort_rejects_grouped_link_key_atomically(
    operation: str, reference: str, key: str
) -> None:
    # Arrange
    workbook = _table_link_source(reference, existing_table=operation == "apply_spec")
    sheet = workbook.worksheet("Report")
    keys = [ruxcel.SortKey(key)]
    expected_tables = ["Sales"] if operation == "apply_spec" else []
    linked, label = ("C2", "z") if key == "Code" else ("B3", "one")

    # Act / Assert
    if operation == "apply_spec":
        table = sheet.table("Sales")
        spec = table.spec
        spec.sort_by = keys
        spec.name = "Changed"
        with pytest.raises(ValueError, match="Formula, Error, and Link cannot be sort keys"):
            table.apply_spec(spec)
    elif operation == "insert_header":
        spec = ruxcel.TableSpec(headers=["Rank", "Label", "Code"], sort_by=keys)
        with pytest.raises(ValueError, match="Formula, Error, and Link cannot be sort keys"):
            sheet.add_table("A2:C4", spec)
    else:
        with pytest.raises(ValueError, match="Formula, Error, and Link cannot be sort keys"):
            sheet.add_table("A1:C4", ruxcel.TableSpec(header_first_row=True, sort_by=keys))

    # Assert
    saved = workbook.to_bytes()
    _assert_table_links(saved, {reference: "https://example.com"})
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert [table.name for table in current.tables()] == expected_tables
        assert [current.cell(f"A{row}").number for row in (2, 3, 4)] == [3, 1, 2]
        assert current.cell(linked).link.url == "https://example.com"
        assert current.cell(linked).link.display_text == label
        assert current.cell("D2").value == "outside"


@pytest.mark.parametrize(
    ("reference", "remaining"),
    [("B2:C2", None), ("B2:D2", "D2"), ("B2:B1048576", "B5:B1048576")],
)
def test_table_delete_trims_grouped_link(reference: str, remaining: str | None) -> None:
    # Arrange
    workbook = _table_link_source(reference, existing_table=True)
    sheet = workbook.worksheet("Report")
    url = "https://example.com"

    # Act
    sheet.table("Sales").delete()
    before_commit = sheet.cell("B2").type
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert before_commit is ruxcel.CellType.EMPTY
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.tables() == []
        for address in ("B2", "C2", "B3", "B4"):
            assert current.cell(address).type is ruxcel.CellType.EMPTY
        for address, label in (("D2", "outside"), ("B5", "below")):
            cell = current.cell(address)
            if remaining and remaining.startswith(address):
                assert cell.type is ruxcel.CellType.LINK
                assert cell.link.url == url
                assert cell.link.display_text == label
            else:
                assert cell.type is ruxcel.CellType.TEXT
                assert cell.value == label
        if remaining == "B5:B1048576":
            assert current.cell("B1048576").link.url == url
    _assert_table_links(saved, {remaining: url} if remaining else {})


@pytest.mark.parametrize("existing_table", [True, False], ids=["apply_spec", "add_table"])
@pytest.mark.parametrize(
    ("reference", "refs", "linked"),
    [
        ("B2:C2", ["B4:C4"], {"B4", "C4"}),
        ("B2:D2", ["B4:C4", "D2"], {"B4", "C4", "D2"}),
        ("B2:B3", ["B2", "B4"], {"B2", "B4"}),
    ],
    ids=["horizontal", "across_edge", "vertical"],
)
def test_table_sort_moves_grouped_link(
    existing_table: bool, reference: str, refs: list[str], linked: set[str]
) -> None:
    # Arrange
    workbook = _table_link_source(reference, existing_table=existing_table)
    sheet = workbook.worksheet("Report")
    keys = [ruxcel.SortKey("Rank")]
    labels = {
        "B2": "one",
        "C2": "a",
        "B3": "two",
        "C3": "b",
        "B4": "three",
        "C4": "z",
        "D2": "outside",
        "B5": "below",
    }

    # Act
    if existing_table:
        table = sheet.table("Sales")
        spec = table.spec
        spec.sort_by = keys
        table.apply_spec(spec)
    else:
        sheet.add_table("A1:C4", ruxcel.TableSpec(header_first_row=True, sort_by=keys))
    before_commit = sheet.cell("C4").type
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert before_commit is (ruxcel.CellType.LINK if "C4" in linked else ruxcel.CellType.TEXT)
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert [current.cell(f"A{row}").number for row in (2, 3, 4)] == [1, 2, 3]
        for address, label in labels.items():
            cell = current.cell(address)
            if address in linked:
                assert cell.type is ruxcel.CellType.LINK
                assert cell.link.url == "https://example.com"
                assert cell.link.display_text == label
            else:
                assert cell.type is ruxcel.CellType.TEXT
                assert cell.value == label
        assert current.cell("D4").type is ruxcel.CellType.EMPTY

    _assert_table_links(saved, dict.fromkeys(refs, "https://example.com"))
    assert _xml_report_text(saved).items() >= labels.items()


@pytest.mark.parametrize("insert_header", [False, True])
def test_table_sort_swaps_linked_formula_and_plain_link(insert_header: bool) -> None:
    # Arrange
    formula_url = "https://example.com/formula"
    plain_url = "https://example.com/plain"
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_matrix(
        "A1",
        [["Rank", "Code"], [2, ruxcel.Formula("=40+2", 42)], [1, ruxcel.Link(plain_url, "one")]],
    )
    report.write("D2", link=formula_url)
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('ref="D2" r:id', 'ref="B2" r:id')
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    keys = [ruxcel.SortKey("Rank")]
    plain, formula = ("B3", "B4") if insert_header else ("B2", "B3")

    # Act
    if insert_header:
        sheet.add_table("A2:B3", ruxcel.TableSpec(headers=["Rank", "Code"], sort_by=keys))
    else:
        sheet.add_table("A1:B3", ruxcel.TableSpec(header_first_row=True, sort_by=keys))
    saved = workbook.to_bytes()

    # Assert
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.cell(plain).link.url == plain_url
        assert current.cell(plain).link.display_text == "one"
        assert current.cell(formula).link.url == formula_url
    _assert_table_links(saved, {plain: plain_url, formula: formula_url})
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert_formula_xml(xml, formula, "40+2", "n", "42")


def test_table_sort_keeps_linked_formula_after_reusing_last_row() -> None:
    # Arrange
    url = "https://example.com/formula"
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_matrix(
        "A1048574", [["Rank", "Code"], [2, "plain"], [1, ruxcel.Formula("=40+2", 42)]]
    )
    report.write("D1048574", link=url)
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('ref="D1048574" r:id', 'ref="B1048576" r:id')
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    spec = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey("Rank")])

    # Act
    table = sheet.add_table("A1048574:B1048576", spec)
    updated = table.spec
    updated.range = "A1048574:B1048575"
    updated.sort_by = []
    table.apply_spec(updated)
    sheet.range("A1048576:B1048576").clear()
    workbook.commit()
    sheet.insert_rows(1048573)
    before_save = sheet.cell("B1048576").link.url
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert before_save == url
    assert restored.cell("B1048576").type is ruxcel.CellType.LINK
    assert restored.cell("B1048576").link.url == url
    _assert_table_links(saved, {"B1048576": url})
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert_formula_xml(xml, "B1048576", "40+2", "n", "42")


def test_table_sort_without_body_preserves_grouped_link() -> None:
    # Arrange
    url = "https://example.com/report"
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_row("A1", [ruxcel.Link(url, "Report"), "Label", "Rank"])
    report.write("B3", text="below")
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('ref="A1" r:id', 'ref="A1:B3" r:id')
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    spec = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey("Rank")])

    # Act / Assert
    with pytest.raises(ValueError, match=r"add_table: Report!B1:C1: .*data row"):
        sheet.add_table("B1:C1", spec)

    # Act
    saved = workbook.to_bytes()

    # Assert
    _assert_table_links(saved, {"A1:B3": url})
    for current in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert current.tables() == []
        assert current.cell("A1").link.display_text == "Report"
        assert current.cell("B1").link.display_text == "Label"
        assert current.cell("A2").link.url == url
        assert current.cell("B3").link.display_text == "below"
        assert current.cell("C1").value == "Rank"


def test_opened_table_sort_moves_direct_styles_with_formula_and_link() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write_matrix(
        "A1",
        [["Rank", "Note"], [2, "first"], [1, "second"], [2, "third"]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    worksheet.write("B2", formula="=1", style=ruxcel.Style(font=ruxcel.Font(bold=True)))
    worksheet.write("B3", link="https://example.com")

    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")
    table = report.table("Sales")
    spec = table.spec
    spec.sort_by = [ruxcel.SortKey("Rank")]
    edited.commit()

    # Act
    table.apply_spec(spec)
    reopened = ruxcel.Workbook.open_read_bytes(edited.to_bytes()).worksheet("Report")

    # Assert
    for result in (report, reopened):
        assert result.cell("A2").number == 1
        assert result.cell("B2").link.url == "https://example.com"
        assert _cell_font(result.cell("B2")).bold is False
        assert result.cell("A3").number == 2
        assert result.cell("B3").formula.expression == "=1"
        assert _cell_font(result.cell("B3")).bold is True


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_writes_all_totals_functions(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write("F3", text="neighbor")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        worksheet = workbook.worksheet("Report")
    totals = {
        "Sum": "sum",
        "Average": "average",
        "Count": "count",
        "Min": "min",
        "Max": "max",
    }
    expected = [
        "SUBTOTAL(109,[Sum])",
        "SUBTOTAL(101,[Average])",
        "SUBTOTAL(103,[Count])",
        "SUBTOTAL(105,[Min])",
        "SUBTOTAL(104,[Max])",
    ]

    # Act
    table = worksheet.write_matrix(
        "A1",
        [["Sum", "Average", "Count", "Min", "Max"], [1, 2, 3, 4, 5]],
        table=ruxcel.TableSpec(header_first_row=True, totals=totals, style="TableStyleLight21"),
    )
    pending = [worksheet.cell(f"{col}3").formula for col in "ABCDE"]
    workbook.commit()
    committed = [worksheet.cell(f"{col}3").formula for col in "ABCDE"]
    saved = workbook.to_bytes()
    repeated = workbook.to_bytes()

    # Assert
    assert table.spec.totals == totals
    assert table.spec.range == "A1:E3"
    for data in saved, repeated:
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        spec = restored.table(table.name).spec
        assert spec.totals == totals
        assert spec.range == "A1:E3"
        assert spec.style == "TableStyleLight21"
        assert spec.headers == ["Sum", "Average", "Count", "Min", "Max"]
        assert [restored.cell(f"{col}2").number for col in "ABCDE"] == [1, 2, 3, 4, 5]
        assert restored.cell("F3").value == "neighbor"
        parts = table_parts(data)
        definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
        assert definition.attrib["ref"] == "A1:E3"
        assert definition.attrib["totalsRowShown"] == "1"
        assert definition.attrib["totalsRowCount"] == "1"
        assert definition.find("{*}autoFilter[@ref='A1:E2']") is not None
        columns = definition.findall("{*}tableColumns/{*}tableColumn")
        assert [column.get("totalsRowFunction") for column in columns] == list(totals.values())
        sheet_xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
        assert [node.text for node in sheet_xml.findall(".//{*}c/{*}f")] == expected
        for col, expression in zip("ABCDE", expected, strict=True):
            assert sheet_xml.find(f".//{{*}}c[@r='{col}3']/{{*}}v") is None
            formula = restored.cell(f"{col}3").formula
            assert formula.expression == f"={expression}"
            assert formula.has_cached_value is False
            assert formula.cached_value is None
    for formulas in pending, committed:
        assert [formula.expression for formula in formulas] == [f"={value}" for value in expected]
        assert all(not formula.has_cached_value for formula in formulas)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_add_table_totals_escape_structured_references(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    headers = ["Amount", "@Amount", "R#", "x'y", "[tax]"]
    report.write_matrix("A1", [headers, [1, 2, 3, 4, 5]])
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        report = workbook.worksheet("Report")
    totals = dict.fromkeys(headers, "sum")
    expected = [
        "SUBTOTAL(109,[Amount])",
        "SUBTOTAL(109,['@Amount])",
        "SUBTOTAL(109,[R'#])",
        "SUBTOTAL(109,[x''y])",
        "SUBTOTAL(109,['[tax']])",
    ]

    # Act
    report.add_table("A1:E2", ruxcel.TableSpec(header_first_row=True, name="Sales", totals=totals))
    pending = [report.cell(f"{col}3").formula.expression for col in "ABCDE"]
    workbook.commit()
    saved = workbook.to_bytes()

    # Assert
    assert pending == [f"={value}" for value in expected]
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    for current in report, restored:
        assert current.table("Sales").spec.totals == totals
        assert [current.cell(f"{col}1").value for col in "ABCDE"] == headers
        assert [current.cell(f"{col}3").formula.expression for col in "ABCDE"] == pending
    parts = table_parts(saved)
    xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert [node.text for node in xml.findall(".//{*}c/{*}f")] == expected


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize("invalid", ["\ufffe", "\uffff"])
def test_table_totals_reference_distinct_spreadsheet_text_headers(
    invalid: str, opened: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        report = workbook.worksheet("Report")
    headers = ["A\rB", "A_x000D_B", "A\x01B", "A_x0001_B", f"A{invalid}B", "FILTER(X)"]
    totals = dict.fromkeys(headers, "sum")
    expected = [
        "SUBTOTAL(109,B4:B5)",
        "SUBTOTAL(109,[A_x000D_B])",
        "SUBTOTAL(109,D4:D5)",
        "SUBTOTAL(109,[A_x0001_B])",
        "SUBTOTAL(109,F4:F5)",
        "SUBTOTAL(109,G4:G5)",
    ]

    # Act
    report.write_matrix(
        "B3",
        [headers, [1, 2, 3, 4, 5, 6], [7, 8, 9, 10, 11, 12]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales", totals=totals),
    )
    saved = workbook.to_bytes()
    resaved = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for data in saved, resaved:
        parts = table_parts(data)
        xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
        assert [node.text for node in xml.findall(".//{*}c/{*}f")] == expected
        assert xml.find(".//{*}f[@t='array']") is None
        definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
        columns = definition.findall("{*}tableColumns/{*}tableColumn")
        assert len({column.attrib["name"] for column in columns}) == len(headers)
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        assert restored.table("Sales").spec.totals == totals
        assert [restored.cell(f"{col}3").value for col in "BCDEFG"] == headers
        for col, formula in zip("BCDEFG", expected, strict=True):
            assert restored.cell(f"{col}6").formula.expression == f"={formula}"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_preserves_spreadsheet_text_headers(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if opened:
        sheet.write("A1", text="old")
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    headers = ["A\rB", "A\x01B", "A_x0001_B", "_x0041_", "_x0😀"]

    # Act
    sheet.write_matrix(
        "A1",
        [headers, [1, 2, 3, 4, 5]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales"),
    )
    saved = workbook.to_bytes()
    resaved = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for data in saved, resaved:
        assert_package_relationships(data)
        definition = ElementTree.fromstring(table_parts(data)["xl/tables/table1.xml"])
        columns = definition.findall("{*}tableColumns/{*}tableColumn")
        assert [column.attrib["name"] for column in columns] == [
            "A\rB",
            "A_x0001_B",
            "A_x005F_x0001_B",
            "_x005F_x0041_",
            "_x0😀",
        ]
        assert _xml_report_text(data)["A1"] == "A_x000D_B"
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        assert restored.table("Sales").spec.headers == headers
        assert [restored.cell(f"{col}1").value for col in "ABCDE"] == headers
        with ruxcel.scan_batches(
            data, sheet="Report", config=ruxcel.BatchConfig(end_column="E")
        ) as batches:
            assert [cell.value for cell in next(batches).rows[0]] == headers


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
def test_excel_table_preserves_distinct_xml_headers_and_totals(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    name = "Report &lt; Budget"
    headers = ["Net\nUSD", "Net&#xA;USD", "Net\tUSD", "Net&lt;USD", "Net<USD"]
    totals = {
        "Net\nUSD": "sum",
        "Net&#xA;USD": "min",
        "Net\tUSD": "max",
        "Net&lt;USD": "average",
        "Net<USD": "count",
    }
    workbook.add_worksheet(name).write_matrix(
        "A1",
        [headers, [1, 2, 3, 4, 5]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales", totals=totals),
    )

    # Act
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        table = workbook.worksheet(name).table("Sales")
        spec = table.spec
        spec.style = "TableStyleDark2"
        table.apply_spec(spec)
    workbook.commit()
    data = workbook.to_bytes()
    sheet = ruxcel.Workbook.open_read_bytes(data).worksheet(name)
    saved = sheet.table("Sales").spec
    config = ruxcel.BatchConfig(end_column="E", batch_size=3)
    with ruxcel.scan_batches(data, sheet=name, config=config) as batches:
        rows = next(batches).rows

    # Assert
    assert saved.headers == headers
    assert saved.totals == totals
    assert saved.style == ("TableStyleDark2" if opened else None)
    assert [sheet.cell(f"{col}1").value for col in "ABCDE"] == headers
    definition = ElementTree.fromstring(table_parts(data)["xl/tables/table1.xml"])
    columns = definition.findall("{*}tableColumns/{*}tableColumn")
    assert [column.attrib["name"] for column in columns] == headers
    assert [column.attrib["totalsRowFunction"] for column in columns] == list(totals.values())
    assert [cell.value for cell in rows[0]] == headers
    assert rows[2][3].formula == "=SUBTOTAL(101,[Net&lt;USD])"
    assert rows[2][4].formula == "=SUBTOTAL(103,[Net<USD])"


def test_scan_batches_preserves_cdata_in_table_headers_and_totals() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1",
        [["Net&lt;USD"], [42]],
        table=ruxcel.TableSpec(header_first_row=True, totals={"Net&lt;USD": "sum"}),
    )

    def use_cdata(xml: str) -> str:
        return xml.replace("Net&amp;lt;USD", "<![CDATA[Net&lt;USD]]>")

    data = replace_zip_part(workbook.to_bytes(), "xl/sharedStrings.xml", use_cdata)
    data = replace_sheet_xml(data, use_cdata)
    config = ruxcel.BatchConfig(end_column="A", batch_size=3)

    # Act
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        rows = next(batches).rows

    # Assert
    parts = table_parts(data)
    assert b"<![CDATA[" in parts["xl/sharedStrings.xml"]
    assert b"<![CDATA[" in parts["xl/worksheets/sheet1.xml"]
    assert rows[0][0].value == "Net&lt;USD"
    assert rows[2][0].formula == "=SUBTOTAL(109,[Net&lt;USD])"


@pytest.mark.parametrize("omitted", ["totalsRowShown", "totalsRowCount"])
def test_excel_table_reads_totals_with_one_attribute(omitted: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write_matrix(
        "A1",
        [["Units"], [42]],
        table=ruxcel.TableSpec(header_first_row=True, name="Stock", totals={"Units": "sum"}),
    )
    part = "xl/tables/table1.xml"
    original = workbook.to_bytes()
    data = replace_zip_part(original, part, lambda xml: xml.replace(f' {omitted}="1"', ""))

    # Act
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    with ZipFile(BytesIO(original)) as before, ZipFile(BytesIO(data)) as after:
        assert before.read(part) != after.read(part)
        assert omitted not in ElementTree.fromstring(after.read(part)).attrib
    assert restored.table("Stock").spec.totals == {"Units": "sum"}


@pytest.mark.parametrize(
    ("original", "variant"),
    [
        ('totalsRowFunction="sum"', "totalsRowFunction='sum'"),
        ('totalsRowFunction="sum"', 'totalsRowFunction = "sum"'),
        ("<table ", "<table\n"),
        ("<tableColumn ", "<tableColumn\n"),
    ],
    ids=["quotes", "spaces", "table", "column"],
)
def test_table_totals_read_xml_attributes(original: str, variant: str) -> None:
    # Arrange
    data = replace_zip_part(
        _stock_with_totals(False).to_bytes(),
        "xl/tables/table1.xml",
        lambda xml: xml.replace(original, variant),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    table = sheet.table("Stock")
    before = table.spec
    spec = table.spec
    spec.totals = None

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    assert before.headers == ["Item", "Value"]
    assert before.totals == {"Value": "sum"}
    assert sheet.cell("B3").type is ruxcel.CellType.EMPTY
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.table("Stock").spec.totals is None
    assert restored.cell("B3").type is ruxcel.CellType.EMPTY
    parts = table_parts(saved)
    worksheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert worksheet.find(".//{*}c[@r='B3']/{*}f") is None


@pytest.mark.parametrize(
    ("original", "variant"),
    [
        ('totalsRowCount="1"', "totalsRowCount='1'"),
        ('totalsRowShown="1"', 'totalsRowShown = "1"'),
        ('autoFilter ref="A1:B2"', "autoFilter ref='A1:B2'"),
        ("<autoFilter ", "<autoFilter\n"),
    ],
    ids=["count", "shown", "filter_quotes", "filter_newline"],
)
def test_table_totals_patch_xml_attributes(original: str, variant: str) -> None:
    # Arrange
    part = "xl/tables/table1.xml"
    data = replace_zip_part(
        _stock_with_totals(False).to_bytes(), part, lambda xml: xml.replace(original, variant)
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    table = workbook.worksheet("Report").table("Stock")
    spec = table.spec
    spec.totals = None

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()
    repeated = workbook.to_bytes()

    # Assert
    assert variant.encode() in table_parts(data)[part]
    for package in saved, repeated:
        definition = ElementTree.fromstring(table_parts(package)[part])
        assert definition.get("ref") == "A1:B2"
        assert definition.get("totalsRowCount", "0") == "0"
        assert definition.get("totalsRowShown") == "0"
        (auto_filter,) = definition.findall("{*}autoFilter")
        assert auto_filter.get("ref") == "A1:B2"
        restored = ruxcel.Workbook.open_read_bytes(package).worksheet("Report")
        assert restored.table("Stock").spec.totals is None
        assert restored.cell("B3").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("header", ["Qty", "三"], ids=["ascii", "multibyte"])
@pytest.mark.parametrize("declaration", [True, False], ids=["declaration", "bare"])
def test_table_totals_patch_utf8_bom(header: str, declaration: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write_matrix(
        "A1",
        [["Total", header], [3, 4]],
        table=ruxcel.TableSpec(header_first_row=True, name="Sales", totals={"Total": "sum"}),
    )
    part = "xl/tables/table1.xml"
    data = replace_zip_part(
        source.to_bytes(),
        part,
        lambda xml: "\ufeff" + (xml if declaration else xml[xml.index("<table ") :]),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    table = workbook.worksheet("Report").table("Sales")
    spec = table.spec
    spec.totals = None

    # Act
    table.apply_spec(spec)
    removed = workbook.to_bytes()

    # Assert
    prefix = b"\xef\xbb\xbf" + (b"<?xml" if declaration else b"<table ")
    xml = table_parts(removed)[part]
    assert xml.startswith(prefix)
    definition = ElementTree.fromstring(xml)
    assert definition.get("ref") == "A1:B2"
    assert definition.find(".//{*}tableColumn[@totalsRowFunction]") is None
    assert [col.get("name") for col in definition.findall(".//{*}tableColumn")] == ["Total", header]

    # Arrange
    reopened = ruxcel.Workbook.open_edit_bytes(removed)
    table = reopened.worksheet("Report").table("Sales")
    spec = table.spec
    spec.totals = {"Total": "sum"}

    # Act
    table.apply_spec(spec)
    restored = reopened.to_bytes()

    # Assert
    xml = table_parts(restored)[part]
    assert xml.startswith(prefix)
    definition = ElementTree.fromstring(xml)
    assert definition.get("ref") == "A1:B3"
    assert definition.find("{*}autoFilter[@ref='A1:B2']") is not None
    sheet = ruxcel.Workbook.open_read_bytes(restored).worksheet("Report")
    assert sheet.table("Sales").spec.headers == ["Total", header]
    assert sheet.table("Sales").spec.totals == {"Total": "sum"}
    assert sheet.cell("A3").formula.expression == "=SUBTOTAL(109,[Total])"


def _resize_table(table: ruxcel.ExcelTable, target: str) -> None:
    spec = table.spec
    spec.range = target
    table.apply_spec(spec)


@pytest.mark.parametrize(
    ("items", "resize_before", "insert", "resize_after", "expected", "body", "by_price", "by_id"),
    [
        (None, None, 5, None, "A11:B13", "A12:B13", "B12:B13", "A12:A13"),
        (1, None, 0, None, "A4:B6", "A5:B6", "B5:B6", "A5:A6"),
        (5, None, 0, None, "A8:B10", "A9:B10", "B9:B10", "A9:A10"),
        (1, None, 2, None, "A6:B8", "A7:B8", "B7:B8", "A7:A8"),
        (None, "A3:B8", 0, None, "A3:B8", "A7:B8", "B7:B8", "A7:A8"),
        (None, "A3:B8", 5, None, "A8:B13", "A12:B13", "B12:B13", "A12:A13"),
        (None, None, 5, "A6:B13", "A6:B13", "A12:B13", "B12:B13", "A12:A13"),
        (None, "A3:B8", 5, "A6:B13", "A6:B13", "A12:B13", "B12:B13", "A12:A13"),
        (1, None, 0, "A3:B6", "A3:B6", "A5:B6", "B5:B6", "A5:A6"),
    ],
    ids=[
        "insert",
        "shrink",
        "grow",
        "render-insert",
        "resize",
        "resize-insert",
        "insert-resize",
        "resize-insert-resize",
        "render-resize",
    ],
)
def test_row_shift_moves_table_sort_state(
    items: int | None,
    resize_before: str | None,
    insert: int,
    resize_after: str | None,
    expected: str,
    body: str,
    by_price: str,
    by_id: str,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_column("C3", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    sheet.write_matrix("A1", [[1]], table=ruxcel.TableSpec(name="Fixed", headers=["V"]))
    sheet.write_matrix(
        "A6", [[1, 8], [2, 4]], table=ruxcel.TableSpec(name="Items", headers=["ID", "Price"])
    )
    sort = (
        '<sortState ref="A7:B8" caseSensitive="1">'
        '<sortCondition descending="1" ref="B7:B8"/>'
        '<sortCondition ref="A7:A8"/>'
        "</sortState>"
    )
    part = "xl/tables/table2.xml"
    data = replace_zip_part(
        source.to_bytes(),
        part,
        lambda xml: xml.replace(
            '<autoFilter ref="A6:B8"/>', f'<autoFilter ref="A6:B8">{sort}</autoFilter>{sort}'
        ),
    )
    original = table_parts(data)

    # Act
    if items is None:
        book = ruxcel.Workbook.open_edit_bytes(data)
    else:
        template = ruxcel.Workbook.open_template_bytes(data)
        book = template.render({"items": [{"name": "Ada"}] * items})
    report = book.worksheet("Report")
    if resize_before:
        _resize_table(report.table("Items"), resize_before)
    if insert:
        book.commit()
        report.insert_rows(3, count=insert)
    if resize_after:
        book.commit()
        _resize_table(report.table("Items"), resize_after)
    saved = book.to_bytes()
    repeated = book.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    resaved = reopened.to_bytes()

    # Assert
    parts = table_parts(saved)
    assert table_parts(repeated) == parts
    assert table_parts(resaved)[part] == parts[part]
    assert parts["xl/tables/table1.xml"] == original["xl/tables/table1.xml"]
    table = ElementTree.fromstring(parts[part])
    assert table.get("ref") == expected
    assert table.find(f"{{*}}autoFilter[@ref='{expected}']") is not None
    for path in "{*}sortState", "{*}autoFilter/{*}sortState":
        (state,) = table.findall(path)
        assert state.attrib == {"ref": body, "caseSensitive": "1"}
        assert [item.attrib for item in state.findall("{*}sortCondition")] == [
            {"ref": by_price, "descending": "1"},
            {"ref": by_id},
        ]
    for current in book, reopened:
        report = current.worksheet("Report")
        assert report.table("Fixed").spec.range == "A1:A2"
        assert report.table("Items").spec.range == expected
        first, last = by_price.split(":")
        assert report.cell(first).number == 8
        assert report.cell(last).number == 4


def test_insert_rows_moves_only_table_sort_references() -> None:
    # Arrange
    part = "xl/tables/table1.xml"
    sort = (
        '<m:sortState xmlns:m="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
        'xmlns:x="urn:extra" ref="$D2:D$2" x:ref="D2">'
        '<m:sortCondition ref="D2" descending="1"></m:sortCondition>'
        '<m:extLst><m:ext uri="urn:test"><x:extra>'
        '<m:sortCondition ref="D2"/>'
        "</x:extra></m:ext></m:extLst></m:sortState>"
    )
    data = replace_zip_part(
        table_workbook(False).to_bytes(),
        part,
        lambda xml: xml.replace("<tableColumns", f"{sort}<tableColumns"),
    )
    book = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    book.worksheet("Report").insert_rows(1)
    saved = book.to_bytes()

    # Assert
    table = ElementTree.fromstring(table_parts(saved)[part])
    (state,) = table.findall("{*}sortState")
    assert state.attrib == {"ref": "$D3:D$3", "{urn:extra}ref": "D2"}
    assert state.find("{*}sortCondition[@ref='D3'][@descending='1']") is not None
    assert state.find(".//{urn:extra}extra/{*}sortCondition[@ref='D2']") is not None


@pytest.mark.parametrize("with_filter", [True, False], ids=["existing", "missing"])
def test_table_totals_patch_prefixed_xml_preserves_sort_state(with_filter: bool) -> None:
    # Arrange
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    part = "xl/tables/table1.xml"
    sort = "<m:sortState ref='A2:B2'><m:sortCondition ref='B2' descending='1'/></m:sortState>"
    filters = (
        f"<m:autoFilter\nref = 'A1:B2' x:ref='other'>{sort}</m:autoFilter>" if with_filter else sort
    )
    source = (
        f"<m:table\nxmlns:m='{main}' xmlns:x='urn:extra' id='1' name='Stock' "
        "displayName = 'Stock' ref='A1:B3' x:totalsRowCount='keep' totalsRowCount = '1'>"
        '<!-- <autoFilter ref="X1:X2"/> -->'
        f"{filters}"
        "<m:tableColumns count='2' x:flag='keep'>"
        "<m:tableColumn id='5' name='Item'/>"
        "<m:tableColumn id='9' name='Value' totalsRowFunction = 'sum' "
        "x:totalsRowFunction='other' x:note='a > \"b\"'>"
        "<m:extLst><m:ext uri='urn:test'><x:info/></m:ext></m:extLst></m:tableColumn>"
        "</m:tableColumns>"
        "<m:tableStyleInfo name='TableStyleLight1' showRowStripes='1'/>"
        "<m:extLst><m:ext uri='urn:test'><x:extra>"
        "<m:autoFilter ref='X1:X2'/><m:tableColumn name='Skip' totalsRowFunction='max'/>"
        "</x:extra></m:ext></m:extLst></m:table>"
    )
    data = replace_zip_part(_stock_with_totals(False).to_bytes(), part, lambda _: source)
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    table = workbook.worksheet("Report").table("Stock")
    before = table.spec
    spec = table.spec
    spec.style = "TableStyleDark2"
    spec.headers = ["Item", "Net\t& Tax"]
    spec.totals = {"Net\t& Tax": "max"}

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    assert before.headers == ["Item", "Value"]
    assert before.totals == {"Value": "sum"}
    assert before.style == "TableStyleLight1"
    ns = {"m": main, "x": "urn:extra"}
    for package in saved, repeated:
        definition = ElementTree.fromstring(table_parts(package)[part])
        assert definition.get("{urn:extra}totalsRowCount") == "keep"
        (auto_filter,) = definition.findall("m:autoFilter", ns)
        assert auto_filter.get("ref") == "A1:B2"
        if with_filter:
            assert auto_filter.get("{urn:extra}ref") == "other"
        state = auto_filter if with_filter else definition
        assert state.find("m:sortState/m:sortCondition[@ref='B2'][@descending='1']", ns) is not None
        assert definition.find(".//x:extra/m:autoFilter[@ref='X1:X2']", ns) is not None
        assert definition.find("m:tableColumns[@x:flag='keep']", ns) is not None
        first, second = definition.findall("m:tableColumns/m:tableColumn", ns)
        assert (first.get("id"), second.get("id")) == ("5", "9")
        assert second.get("name") == "Net\t& Tax"
        assert second.get("totalsRowFunction") == "max"
        assert second.get("{urn:extra}totalsRowFunction") == "other"
        assert second.get("{urn:extra}note") == 'a > "b"'
        assert second.find("m:extLst/m:ext/x:info", ns) is not None
        assert definition.find("m:tableStyleInfo[@showRowStripes='1']", ns) is not None
        restored = ruxcel.Workbook.open_read_bytes(package).worksheet("Report")
        current = restored.table("Stock").spec
        assert current.totals == {"Net\t& Tax": "max"}
        assert current.style == "TableStyleDark2"
        assert restored.cell("B3").formula.expression == "=SUBTOTAL(104,[Net\t& Tax])"


def test_table_totals_keep_unnamed_style_flags() -> None:
    # Arrange
    part = "xl/tables/table1.xml"
    data = replace_zip_part(
        _stock_with_totals(False).to_bytes(),
        part,
        lambda xml: xml.replace("</table>", "<tableStyleInfo showRowStripes='1'/></table>"),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    table = workbook.worksheet("Report").table("Stock")
    spec = table.spec
    spec.totals = None

    # Act
    table.apply_spec(spec)
    saved = workbook.to_bytes()

    # Assert
    definition = ElementTree.fromstring(table_parts(saved)[part])
    assert definition.find("{*}tableStyleInfo[@showRowStripes='1']") is not None
    assert definition.find(".//{*}tableColumn[@totalsRowFunction]") is None


def _sales_pivot_package(source: str = 'name="Sales"', *, table_name: str = "Sales") -> bytes:
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write_matrix(
        "A1",
        [["Sales"], [1]],
        table=ruxcel.TableSpec(header_first_row=True, name=table_name),
    )
    workbook.add_worksheet("Pivot")
    workbook.add_worksheet("Other").write_matrix("A1", [["Sales"], [2]])
    package = _with_pivot_package(workbook.to_bytes(), source=source, output_sheet=2)
    return replace_zip_part(
        package,
        "xl/pivotCache/pivotCacheDefinition1.xml",
        lambda xml: xml.replace(
            "</cacheSource>",
            '</cacheSource><cacheFields count="1"><cacheField name="Sales">'
            "<sharedItems/></cacheField></cacheFields>",
        ),
    )


def _rename_table(table: ruxcel.ExcelTable, *names: str) -> None:
    for name in names:
        spec = table.spec
        spec.name = name
        table.apply_spec(spec)


def _assert_sales_pivot(data: bytes, source_name: str) -> None:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        cache = ElementTree.fromstring(archive.read("xl/pivotCache/pivotCacheDefinition1.xml"))
    source = cache.find("{*}cacheSource/{*}worksheetSource")
    field = cache.find("{*}cacheFields/{*}cacheField")
    assert source is not None
    assert source.get("name") == source_name
    assert field is not None
    assert field.get("name") == "Sales"
    assert cache.get("refreshOnLoad") == "1"


def _assert_pivot_source_protected(report: ruxcel.Worksheet, name: str) -> None:
    with pytest.raises(ValueError, match="Pivot source Table"):
        report.clear()
    with pytest.raises(ValueError, match="Pivot source Table"):
        report.table(name).delete()
    assert report.cell("A2").number == 1


_PIVOT_PARTS = '<pivotTableParts count="1"><pivotTablePart r:id="rId1"/></pivotTableParts>'
_PIVOT_RELATIONSHIPS = "xl/worksheets/_rels/sheet2.xml.rels"
_PIVOT_CACHE_LINK = "xl/pivotTables/_rels/pivotTable1.xml.rels"
_PIVOT_RECORDS_LINK = "xl/pivotCache/_rels/pivotCacheDefinition1.xml.rels"
_PIVOT_CACHE_WITH_LINK = (
    '<pivotCacheDefinition xmlns:r="http://schemas.openxmlformats.org/officeDocument/'
    '2006/relationships"'
)
_PIVOT_ID_NAMESPACE = (
    'xmlns:q="http://schemas.openxmlformats.org/officeDocument/2006/relation&#115;hips"'
)


@pytest.mark.parametrize(
    ("part", "original", "replacement"),
    [
        (_PIVOT_RELATIONSHIPS, 'Id="rId1"', "Id='rId1'"),
        (
            _PIVOT_RELATIONSHIPS,
            (
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/'
                '2006/relationships/pivotTable" Target="../pivotTables/pivotTable1.xml"/>'
            ),
            (
                '<p:Relationship xmlns:p="http://schemas.openxmlformats.org/package/2006/relationships" '
                'Target="/xl/pivotTables/pivotTable1.xml" TargetMode="Internal" Id="rId&#49;" '
                'Type="http://purl.oclc.org/ooxml/officeDocument/relationships/pivotTable">'
                "</p:Relationship>"
            ),
        ),
        ("xl/worksheets/sheet2.xml", _PIVOT_PARTS, ""),
        ("xl/_rels/workbook.xml.rels", 'Id="rId99"', "Id='rId99'"),
        (_PIVOT_RECORDS_LINK, '"', "'"),
        (
            "xl/pivotCache/pivotCacheDefinition1.xml",
            "<pivotCacheDefinition ",
            _PIVOT_CACHE_WITH_LINK + ' r:id="rId1" ',
        ),
        ("xl/workbook.xml", 'cacheId="1" r:id="rId99"', "r:id='rId99' cacheId='1'"),
        (
            "xl/workbook.xml",
            'cacheId="1" r:id=',
            f'cacheId="1" {_PIVOT_ID_NAMESPACE} q:id=',
        ),
        (
            "xl/worksheets/sheet2.xml",
            "<pivotTablePart r:id=",
            f"<pivotTablePart {_PIVOT_ID_NAMESPACE} q:id=",
        ),
        (
            "xl/worksheets/sheet2.xml",
            "<pivotTablePart r:id=",
            '<pivotTablePart xmlns:x="urn:vendor" x:id="missing" r:id=',
        ),
        ("xl/pivotTables/pivotTable1.xml", '"', "'"),
        ("[Content_Types].xml", '"', "'"),
        ("[Content_Types].xml", "spreadsheetml.pivotTable+xml", "spreadsheetml.pivottable+xml"),
    ],
    ids=[
        "single-quotes",
        "paired-prefixed-absolute",
        "relationship-only",
        "cache-link",
        "records-link",
        "explicit-records-id",
        "workbook-cache",
        "cache-id-namespace",
        "output-id-namespace",
        "distinct-id-namespaces",
        "table-definition",
        "content-types",
        "lowercase-mime",
    ],
)
def test_pivot_resolves_output_relationship(part: str, original: str, replacement: str) -> None:
    # Arrange
    source = _sales_pivot_package()
    with ZipFile(BytesIO(source)) as archive:
        assert original in archive.read(part).decode()
    package = replace_zip_part(source, part, lambda xml: xml.replace(original, replacement))
    assert_package_relationships(package)

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(package)
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for data in (saved, reopened.to_bytes()):
        _assert_sales_pivot(data, "Sales")
        with ZipFile(BytesIO(package)) as before, ZipFile(BytesIO(data)) as after:
            for preserved in (
                _PIVOT_RELATIONSHIPS,
                "xl/pivotTables/pivotTable1.xml",
                _PIVOT_CACHE_LINK,
                _PIVOT_RECORDS_LINK,
                "xl/pivotCache/pivotCacheRecords1.xml",
            ):
                assert after.read(preserved) == before.read(preserved)

    # Act / Assert
    for book in (edited, reopened):
        _assert_pivot_source_protected(book.worksheet("Report"), "Sales")
        with pytest.raises(ValueError, match="Pivot source or output"):
            book.worksheet("Pivot").insert_rows(2)

    # Act
    reopened.worksheet("Pivot").clear()
    reopened.worksheet("Report").table("Sales").delete()
    cleared = reopened.to_bytes()
    restored = ruxcel.Workbook.open_edit_bytes(cleared)

    # Assert
    for data in (cleared, restored.to_bytes()):
        _assert_pivots_and_table_removed(data)


@pytest.mark.parametrize(
    "declaration",
    [
        '<pivotTableParts count="1"/>',
        '<pivotTableParts count="2"><pivotTablePart r:id="rId1"/></pivotTableParts>',
        _PIVOT_PARTS.replace('count="1"', 'count="1" count="2"'),
        _PIVOT_PARTS.replace('r:id="rId1"', 'r:id="rId1" r:id="missing"'),
        _PIVOT_PARTS.replace('r:id="rId1"', f'r:id="rId1" {_PIVOT_ID_NAMESPACE} q:id="missing"'),
        "<pivotTableParts><pivotTablePart/></pivotTableParts>",
        '<pivotTableParts><pivotTablePart r:id="missing"/></pivotTableParts>',
        (
            '<pivotTableParts><pivotTablePart r:id="rId1"/>'
            '<pivotTablePart r:id="rId1"/></pivotTableParts>'
        ),
        _PIVOT_PARTS + '<pivotTableParts><pivotTablePart r:id="missing"/></pivotTableParts>',
    ],
    ids=[
        "empty",
        "wrong-count",
        "duplicate-count",
        "duplicate-id-attribute",
        "duplicate-expanded-id",
        "no-id",
        "unknown-id",
        "duplicate-id",
        "duplicate-section",
    ],
)
def test_pivot_rejects_broken_output_declaration(declaration: str) -> None:
    # Arrange
    package = replace_zip_part(
        _sales_pivot_package(),
        "xl/worksheets/sheet2.xml",
        lambda xml: xml.replace(_PIVOT_PARTS, declaration),
    )

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(package)


@pytest.mark.parametrize(
    ("part", "original", "replacement"),
    [
        (_PIVOT_RELATIONSHIPS, 'Id="rId1"', 'Id="rId1" TargetMode="External"'),
        (_PIVOT_RELATIONSHIPS, 'Target="../pivotTables/pivotTable1.xml"', ""),
        (_PIVOT_RELATIONSHIPS, "pivotTable1.xml", "missing.xml"),
        (_PIVOT_RELATIONSHIPS, "../pivotTables/", "../../../xl/pivotTables/"),
        (_PIVOT_RELATIONSHIPS, "officeDocument/2006", "foreign"),
        (_PIVOT_RELATIONSHIPS, "</Relationships>", ""),
        (_PIVOT_RELATIONSHIPS, "/>", ' Target="missing"/>'),
        (_PIVOT_RELATIONSHIPS, "/>", ' TargetMode="Internal" TargetMode="External"/>'),
        (_PIVOT_RELATIONSHIPS, "</Relationships>", "</Relationships><other/>"),
        (
            _PIVOT_RELATIONSHIPS,
            "</Relationships>",
            (
                '<Relationship Id="rId1" Type="urn:other" TargetMode="External" '
                'Target="https://example.org/other"/></Relationships>'
            ),
        ),
        (_PIVOT_CACHE_LINK, 'Id="rId1"', 'Id="rId1" TargetMode="External"'),
        (_PIVOT_CACHE_LINK, '/pivotCacheDefinition"', '/other"'),
        (_PIVOT_CACHE_LINK, "pivotCacheDefinition1.xml", "missing.xml"),
        ("xl/_rels/workbook.xml.rels", 'Id="rId99"', 'Id="rId99" TargetMode="External"'),
        (_PIVOT_RECORDS_LINK, 'Id="rId1"', 'Id="rId1" TargetMode="External"'),
        (
            "xl/pivotCache/pivotCacheDefinition1.xml",
            "<pivotCacheDefinition ",
            _PIVOT_CACHE_WITH_LINK + ' r:id="missing" ',
        ),
        ("xl/pivotTables/pivotTable1.xml", 'cacheId="1"', 'cacheId="2"'),
        ("xl/pivotTables/pivotTable1.xml", "</pivotTableDefinition>", ""),
        ("xl/pivotCache/pivotCacheDefinition1.xml", "</pivotCacheDefinition>", ""),
        (
            "xl/workbook.xml",
            "</pivotCaches>",
            '</pivotCaches><pivotCaches><pivotCache cacheId="2" r:id="broken"/></pivotCaches>',
        ),
        ("[Content_Types].xml", "spreadsheetml.pivotTable+xml", "spreadsheetml.table+xml"),
        (
            "[Content_Types].xml",
            'PartName="/xl/pivotTables/pivotTable1.xml"',
            'PartName="/xl/pivotTables/pivotTable1.xml" PartName="/missing"',
        ),
    ],
    ids=[
        "external",
        "no-target",
        "missing-part",
        "outside-package",
        "foreign-type",
        "truncated-relationships",
        "duplicate-target",
        "duplicate-target-mode",
        "extra-root",
        "conflicting-id",
        "external-table-cache",
        "wrong-cache-type",
        "wrong-table-cache",
        "external-workbook-cache",
        "external-records",
        "unknown-records-id",
        "unknown-cache",
        "incomplete-table",
        "incomplete-cache",
        "duplicate-caches",
        "wrong-content-type",
        "duplicate-part-name",
    ],
)
def test_pivot_rejects_invalid_output_relationship(
    part: str, original: str, replacement: str
) -> None:
    # Arrange
    package = replace_zip_part(
        _sales_pivot_package(),
        "xl/worksheets/sheet2.xml",
        lambda xml: xml.replace(_PIVOT_PARTS, ""),
    )
    damaged = replace_zip_part(package, part, lambda xml: xml.replace(original, replacement))

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(damaged)


@pytest.mark.parametrize(
    ("part", "element", "extra"),
    [
        ("xl/pivotTables/pivotTable1.xml", "location", '<location ref="B10:C15"/>'),
        (
            "xl/pivotCache/pivotCacheDefinition1.xml",
            "worksheetSource",
            '<worksheetSource sheet="Other" ref="A1:A2"/>',
        ),
        (
            "xl/pivotCache/pivotCacheDefinition1.xml",
            "cacheSource",
            '<cacheSource type="worksheet"><worksheetSource sheet="Other" ref="A1:A2"/></cacheSource>',
        ),
    ],
    ids=["location", "worksheet-source", "cache-source"],
)
def test_pivot_rejects_ambiguous_definition(part: str, element: str, extra: str) -> None:
    # Arrange
    package = replace_zip_part(
        _sales_pivot_package(),
        part,
        lambda xml: xml.replace(f"<{element} ", f"{extra}<{element} "),
    )
    assert_package_relationships(package)

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(package)


_PIVOT_XML_ROOTS = [
    (_PIVOT_RELATIONSHIPS, "Relationships"),
    ("xl/pivotTables/pivotTable1.xml", "pivotTableDefinition"),
    ("xl/pivotCache/pivotCacheDefinition1.xml", "pivotCacheDefinition"),
]


@pytest.mark.parametrize(("part", "root"), _PIVOT_XML_ROOTS)
@pytest.mark.parametrize("extra", ["<other/>", "unexpected"], ids=["extra-root", "text"])
def test_pivot_rejects_content_before_root(part: str, root: str, extra: str) -> None:
    # Arrange
    package = replace_zip_part(
        _sales_pivot_package(),
        part,
        lambda xml: xml.replace(f"<{root} ", f"{extra}<{root} "),
    )

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(package)


@pytest.mark.parametrize(("part", "root"), _PIVOT_XML_ROOTS)
def test_pivot_preserves_xml_prolog(part: str, root: str) -> None:
    # Arrange
    prefix = "\n<!-- Pivot --><?vendor report?>\n"
    package = replace_zip_part(
        _sales_pivot_package(),
        part,
        lambda xml: xml.replace(f"<{root} ", f"{prefix}<{root} "),
    )

    # Act
    saved = ruxcel.Workbook.open_edit_bytes(package).to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for data in (saved, reopened.to_bytes()):
        _assert_sales_pivot(data, "Sales")
        with ZipFile(BytesIO(data)) as archive:
            xml = archive.read(part)
            assert prefix.encode() in xml
            assert ElementTree.fromstring(xml).tag.endswith(f"}}{root}")


@pytest.mark.parametrize(
    ("part", "element"),
    [
        ("xl/workbook.xml", "pivotCache"),
        ("xl/pivotCache/pivotCacheDefinition1.xml", "pivotCacheDefinition"),
        ("xl/pivotCache/pivotCacheDefinition1.xml", "cacheSource"),
        ("xl/pivotCache/pivotCacheDefinition1.xml", "worksheetSource"),
        ("xl/pivotTables/pivotTable1.xml", "pivotTableDefinition"),
        ("xl/pivotTables/pivotTable1.xml", "location"),
        (_PIVOT_RELATIONSHIPS, "Relationship"),
    ],
)
def test_pivot_rejects_duplicate_expanded_attribute(part: str, element: str) -> None:
    # Arrange
    attributes = 'xmlns:p="urn:vendor" xmlns:q="urn:vend&#111;r" p:code="A" q:code="B"'
    package = replace_zip_part(
        _sales_pivot_package(),
        part,
        lambda xml: xml.replace(f"<{element} ", f"<{element} {attributes} "),
    )

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(package)


def test_pivot_resolves_default_content_type() -> None:
    # Arrange
    default = '<Default Extension="xml" ContentType="application/xml"/>'
    override = '<Override PartName="/xl/pivotTables/pivotTable1.xml"'
    package = replace_zip_part(
        _sales_pivot_package(),
        "[Content_Types].xml",
        lambda xml: xml.replace(default, "").replace(override, '<Default Extension="xml"'),
    )
    assert_package_relationships(package)

    # Act
    saved = ruxcel.Workbook.open_edit_bytes(package).to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    _assert_sales_pivot(saved, "Sales")

    # Act / Assert
    _assert_pivot_source_protected(reopened.worksheet("Report"), "Sales")


def test_pivot_rejects_wrong_override_despite_matching_default() -> None:
    # Arrange
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.pivotTable+xml"
    package = replace_zip_part(
        _sales_pivot_package(),
        "[Content_Types].xml",
        lambda xml: xml.replace(mime, "application/xml").replace(
            '<Default Extension="xml" ContentType="application/xml"/>',
            f'<Default Extension="xml" ContentType="{mime}"/>',
        ),
    )

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package: table content type"):
        ruxcel.Workbook.open_edit_bytes(package)


@pytest.mark.parametrize("part", [_PIVOT_RELATIONSHIPS, "xl/worksheets/_RELS/sheet2.xml.ReLs"])
@pytest.mark.parametrize("kind", ["pivotTable", "table"])
def test_clear_pivot_preserves_unrelated_relationship(part: str, kind: str) -> None:
    # Arrange
    neighbor = (
        f'<Relationship Id="rOther" Type="urn:vendor/{kind}" '
        'TargetMode="External" Target="https://example.org/other"/>'
    )
    package = replace_zip_part(
        _sales_pivot_package(),
        _PIVOT_RELATIONSHIPS,
        lambda xml: xml.replace("</Relationships>", neighbor + "</Relationships>"),
    )
    package = _rename_zip_part(package, _PIVOT_RELATIONSHIPS, part)
    book = ruxcel.Workbook.open_edit_bytes(package)

    # Act
    book.worksheet("Pivot").clear()
    saved = book.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        (remaining,) = ElementTree.fromstring(archive.read(part))
        assert remaining.attrib == ElementTree.fromstring(neighbor).attrib


@pytest.mark.parametrize(
    ("part", "kind", "target"),
    [
        (_PIVOT_RELATIONSHIPS, "pivotTable", "../pivotTables/pivotTable1.xml"),
        (
            "xl/_rels/workbook.xml.rels",
            "pivotCacheDefinition",
            "pivotCache/pivotCacheDefinition1.xml",
        ),
        (
            "xl/_rels/workbook.xml.rels",
            "pivotCacheRecords",
            "/xl/pivotCache/pivotCacheRecords1.xml",
        ),
    ],
    ids=["output", "cache", "records"],
)
def test_clear_pivot_rejects_dangling_vendor_relationship(
    part: str, kind: str, target: str
) -> None:
    # Arrange
    neighbor = f'<Relationship Id="rOther" Type="urn:vendor/{kind}" Target="{target}"/>'
    expected = ElementTree.fromstring(neighbor).attrib
    package = replace_zip_part(
        _sales_pivot_package(),
        part,
        lambda xml: xml.replace("</Relationships>", neighbor + "</Relationships>"),
    )
    book = ruxcel.Workbook.open_edit_bytes(package)

    # Act
    saved = book.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        links = ElementTree.fromstring(archive.read(part))
        assert any(link.attrib == expected for link in links)

    # Act / Assert
    book.worksheet("Pivot").clear()
    with pytest.raises(OSError, match="deleted Pivot part"):
        book.to_bytes()


@pytest.mark.parametrize("part", ["_RELS/sheet3.xml.rels", "_rels/sheet3.xml.RELS"])
def test_clear_pivot_checks_mixed_case_relationship_parts(part: str) -> None:
    # Arrange
    package = BytesIO(_sales_pivot_package())
    with ZipFile(package, "a") as archive:
        link = archive.read(_PIVOT_RELATIONSHIPS).replace(
            b"http://schemas.openxmlformats.org/officeDocument/2006/relationships/pivotTable",
            b"urn:vendor/pivotTable",
        )
        archive.writestr(f"xl/worksheets/{part}", link)
    assert_package_relationships(package.getvalue())
    book = ruxcel.Workbook.open_edit_bytes(package.getvalue())

    # Act / Assert
    book.worksheet("Pivot").clear()
    with pytest.raises(OSError, match="deleted Pivot part"):
        book.to_bytes()


@pytest.mark.parametrize(("table_name", "source_name"), [("Sales", "sales"), ("sales", "Sales")])
@pytest.mark.parametrize(
    "names",
    [(), ("SALES",), ("Revenue", "Sales2")],
    ids=["no-op", "case-only", "twice"],
)
def test_pivot_resolves_table_name_case_insensitively(
    table_name: str,
    source_name: str,
    names: tuple[str, ...],
) -> None:
    # Arrange
    package = _sales_pivot_package(f'name="{source_name}"', table_name=table_name)
    edited = ruxcel.Workbook.open_edit_bytes(package)
    report = edited.worksheet("Report")
    table = report.table(source_name)

    # Act
    _rename_table(table, *names)
    if names:
        edited.worksheet("Other").clear()
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    expected_table = names[-1] if names else table_name
    assert reopened.worksheet("Report").table(expected_table).name == expected_table
    for data in (saved, reopened.to_bytes()):
        _assert_sales_pivot(data, names[-1] if names else source_name)

    # Act / Assert
    for workbook in (edited, reopened):
        _assert_pivot_source_protected(workbook.worksheet("Report"), expected_table)


@pytest.mark.parametrize("names", [("Revenue",), ("Revenue", "Sales2")], ids=["once", "twice"])
@pytest.mark.parametrize("clear_other", [False, True], ids=["direct", "after-other-clear"])
@pytest.mark.parametrize("operation", ["clear", "delete"])
def test_renamed_pivot_source_is_protected(
    names: tuple[str, ...],
    clear_other: bool,
    operation: str,
) -> None:
    # Arrange
    package = _sales_pivot_package()
    edited = ruxcel.Workbook.open_edit_bytes(package)
    report = edited.worksheet("Report")
    table = report.table("Sales")
    _rename_table(table, *names)
    if clear_other:
        edited.worksheet("Other").clear()
    remove = report.clear if operation == "clear" else table.delete

    # Act / Assert
    with pytest.raises(ValueError, match="Pivot source Table"):
        remove()
    assert table.name == names[-1]
    assert report.cell("A1").value == "Sales"
    assert report.cell("A2").number == 1

    # Act
    edited.commit()
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    restored = reopened.worksheet("Report")

    # Assert
    assert restored.table(names[-1]).name == names[-1]
    assert restored.cell("A1").value == "Sales"
    assert restored.cell("A2").number == 1

    # Act / Assert
    _assert_pivot_source_protected(restored, names[-1])
    for data in (saved, reopened.to_bytes()):
        _assert_sales_pivot(data, names[-1])
        with ZipFile(BytesIO(package)) as before, ZipFile(BytesIO(data)) as after:
            for part in before.namelist():
                if part.endswith(".rels"):
                    assert after.read(part) == before.read(part)


@pytest.mark.parametrize("prefixed", [False, True], ids=["plain", "prefix-single-quotes"])
def test_pivot_rename_preserves_matching_cache_field(prefixed: bool) -> None:
    # Arrange
    package = _sales_pivot_package()
    part = "xl/pivotCache/pivotCacheDefinition1.xml"
    if prefixed:
        namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        package = replace_zip_part(
            package,
            part,
            lambda xml: xml.replace(
                '<worksheetSource name="Sales"/>',
                f"<x:worksheetSource xmlns:x='{namespace}' name='Sales'/>",
            ),
        )
    edited = ruxcel.Workbook.open_edit_bytes(package)
    table = edited.worksheet("Report").table("Sales")

    # Act
    _rename_table(table, "Revenue", "Sales2")
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    assert reopened.worksheet("Report").table("Sales2").spec.headers == ["Sales"]
    for data in (saved, reopened.to_bytes()):
        _assert_sales_pivot(data, "Sales2")


def test_pivot_range_field_name_does_not_protect_unrelated_table() -> None:
    # Arrange
    package = _sales_pivot_package('sheet="Other" ref="A1:A2"')
    edited = ruxcel.Workbook.open_edit_bytes(package)

    # Act
    edited.worksheet("Report").clear()
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    assert restored.worksheet("Report").tables() == []
    assert restored.worksheet("Other").cell("A2").number == 2
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        cache = ElementTree.fromstring(archive.read("xl/pivotCache/pivotCacheDefinition1.xml"))
        source = cache.find("{*}cacheSource/{*}worksheetSource")
        assert source is not None
        assert source.attrib == {"sheet": "Other", "ref": "A1:A2"}


def _shared_sales_pivot_package() -> bytes:
    package = replace_zip_part(
        _sales_pivot_package('name="sales"'),
        "xl/worksheets/sheet3.xml",
        lambda xml: xml.replace(
            "</worksheet>",
            '<pivotTableParts count="1"><pivotTablePart r:id="rId1"/></pivotTableParts>'
            "</worksheet>",
        ),
    )
    package = replace_zip_part(
        package,
        "[Content_Types].xml",
        lambda xml: xml.replace(
            "</Types>",
            '<Override ContentType="application/vnd.openxmlformats-officedocument.'
            'spreadsheetml.pivotTable+xml" PartName="/xl/pivotTables/pivotTable2.xml"/>'
            "</Types>",
        ),
    )
    output = BytesIO(package)
    with ZipFile(output, "a") as archive:
        relationships = archive.read("xl/worksheets/_rels/sheet2.xml.rels")
        archive.writestr(
            "xl/worksheets/_rels/sheet3.xml.rels",
            relationships.replace(b"pivotTable1.xml", b"pivotTable2.xml"),
        )
        definition = archive.read("xl/pivotTables/pivotTable1.xml")
        archive.writestr(
            "xl/pivotTables/pivotTable2.xml",
            definition.replace(b'name="Pivot"', b'name="OtherPivot"').replace(b"A1:B4", b"D1:E4"),
        )
        archive.writestr(
            "xl/pivotTables/_rels/pivotTable2.xml.rels",
            archive.read("xl/pivotTables/_rels/pivotTable1.xml.rels"),
        )
    return output.getvalue()


def separate_sales_pivot_caches() -> bytes:
    with ZipFile(BytesIO(_shared_sales_pivot_package())) as archive:
        parts = {part: archive.read(part) for part in archive.namelist()}

    workbook = "xl/workbook.xml"
    parts[workbook] = parts[workbook].replace(
        b'<pivotCache cacheId="1" r:id="rId99"/>',
        b'<pivotCache cacheId="1" r:id="rId99"></pivotCache><pivotCache cacheId="2" r:id="rId98"/>',
    )
    relationships = "xl/_rels/workbook.xml.rels"
    parts[relationships] = parts[relationships].replace(
        b"</Relationships>",
        b'<Relationship Id="rId98" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        b'relationships/pivotCacheDefinition" Target="pivotCache/pivotCacheDefinition2.xml"/>'
        b"</Relationships>",
    )
    types = "[Content_Types].xml"
    parts[types] = parts[types].replace(
        b"</Types>",
        b'<Override PartName="/xl/pivotCache/pivotCacheDefinition2.xml" '
        b'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.'
        b'pivotCacheDefinition+xml"/></Types>',
    )
    cache = "xl/pivotCache/pivotCacheDefinition1.xml"
    parts["xl/pivotCache/pivotCacheDefinition2.xml"] = parts[cache]
    definition = "xl/pivotTables/pivotTable2.xml"
    parts[definition] = parts[definition].replace(b'cacheId="1"', b'cacheId="2"')
    link = "xl/pivotTables/_rels/pivotTable2.xml.rels"
    parts[link] = parts[link].replace(b"pivotCacheDefinition1.xml", b"pivotCacheDefinition2.xml")
    output = BytesIO()
    with ZipFile(output, "w") as archive:
        for part, content in parts.items():
            archive.writestr(part, content)
    return output.getvalue()


def test_pivot_rejects_mismatched_caches() -> None:
    # Arrange
    package = replace_zip_part(
        separate_sales_pivot_caches(),
        _PIVOT_CACHE_LINK,
        lambda xml: xml.replace("pivotCacheDefinition1.xml", "pivotCacheDefinition2.xml"),
    )
    assert_package_relationships(package)

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(package)


def test_pivot_rejects_multiple_ids_for_one_cache_definition() -> None:
    # Arrange
    package = separate_sales_pivot_caches()
    for part in ("xl/_rels/workbook.xml.rels", "xl/pivotTables/_rels/pivotTable2.xml.rels"):
        package = replace_zip_part(
            package,
            part,
            lambda xml: xml.replace("pivotCacheDefinition2.xml", "pivotCacheDefinition1.xml"),
        )
    assert_package_relationships(package)

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(package)


def test_pivot_rejects_multiple_sheets_for_one_table_definition() -> None:
    # Arrange
    package = replace_zip_part(
        _shared_sales_pivot_package(),
        "xl/worksheets/_rels/sheet3.xml.rels",
        lambda xml: xml.replace("pivotTable2.xml", "pivotTable1.xml"),
    )
    assert_package_relationships(package)

    # Act / Assert
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(package)


def _assert_pivots_and_table_removed(data: bytes) -> None:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        names = set(archive.namelist())
        assert not any(
            name.startswith(("xl/pivotCache/", "xl/pivotTables/", "xl/tables/")) for name in names
        )
        types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
        for override in types.findall("{*}Override"):
            assert override.attrib["PartName"].lstrip("/") in names


@pytest.mark.parametrize(
    ("cleared", "removed", "kept", "relationship"),
    [("Pivot", 1, 2, "rId98"), ("Other", 2, 1, "rId99")],
    ids=["paired", "empty"],
)
def test_clear_pivot_preserves_other_cache(
    cleared: str,
    removed: int,
    kept: int,
    relationship: str,
) -> None:
    # Arrange
    package = separate_sales_pivot_caches()
    edited = ruxcel.Workbook.open_edit_bytes(package)
    _rename_table(edited.worksheet("Report").table("Sales"), "Revenue")

    # Act
    edited.worksheet(cleared).clear()
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    id_attribute = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    for data in (saved, reopened.to_bytes()):
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            (entry,) = workbook.findall("{*}pivotCaches/{*}pivotCache")
            assert entry.attrib == {"cacheId": str(kept), id_attribute: relationship}
            assert f"xl/pivotCache/pivotCacheDefinition{removed}.xml" not in archive.namelist()
            cache_part = f"xl/pivotCache/pivotCacheDefinition{kept}.xml"
            cache = ElementTree.fromstring(archive.read(cache_part))
            source = cache.find("{*}cacheSource/{*}worksheetSource")
            assert source is not None
            assert source.get("name") == "Revenue"

    # Act / Assert
    _assert_pivot_source_protected(reopened.worksheet("Report"), "Revenue")


@pytest.mark.parametrize(("first", "last"), [("Pivot", "Other"), ("Other", "Pivot")])
def test_clear_pivot_keeps_records_until_last_cache(first: str, last: str) -> None:
    # Arrange
    package = BytesIO(separate_sales_pivot_caches())
    records = "xl/pivotCache/pivotCacheRecords1.xml"
    with ZipFile(package, "a") as archive:
        expected = archive.read(records)
        archive.writestr(
            "xl/pivotCache/_rels/pivotCacheDefinition2.xml.rels",
            archive.read(_PIVOT_RECORDS_LINK),
        )
    assert_package_relationships(package.getvalue())
    book = ruxcel.Workbook.open_edit_bytes(package.getvalue())

    # Act
    book.worksheet(first).clear()
    saved = book.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        assert archive.read(records) == expected

    # Act
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    reopened.worksheet(last).clear()
    reopened.worksheet("Report").clear()
    cleared = reopened.to_bytes()

    # Assert
    _assert_pivots_and_table_removed(cleared)
    _assert_pivots_and_table_removed(ruxcel.Workbook.open_edit_bytes(cleared).to_bytes())


def _rename_zip_part(data: bytes, part: str, replacement: str) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as archive:
        for name in source.namelist():
            archive.writestr(replacement if name == part else name, source.read(name))
    return output.getvalue()


@pytest.mark.parametrize("part", [_PIVOT_RELATIONSHIPS, _PIVOT_CACHE_LINK, _PIVOT_RECORDS_LINK])
def test_pivot_rejects_duplicate_relationship_part_names(part: str) -> None:
    # Arrange
    package = BytesIO(_sales_pivot_package())
    with ZipFile(package, "a") as archive:
        archive.writestr(part.replace(".rels", ".ReLs"), archive.read(part))

    # Act / Assert
    with pytest.raises(OSError, match="duplicate package part"):
        ruxcel.Workbook.open_edit_bytes(package.getvalue())


_MIXED_PIVOT_RELATIONSHIPS = [
    "xl/worksheets/_RELS/sheet2.xml.rels",
    "xl/worksheets/_rels/sheet2.xml.ReLs",
]


@pytest.mark.parametrize("part", _MIXED_PIVOT_RELATIONSHIPS)
def test_pivot_output_keeps_new_link_in_mixed_case_relationships(part: str) -> None:
    # Arrange
    package = _rename_zip_part(_sales_pivot_package(), _PIVOT_RELATIONSHIPS, part)
    book = ruxcel.Workbook.open_edit_bytes(package)
    url = "https://example.com/doc"
    config = ruxcel.BatchConfig(start_column="D", end_column="D", metadata=True)

    # Act
    book.worksheet("Pivot").write("D1", link=ruxcel.Link(url, "Document"))
    saved = book.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    with ruxcel.scan_batches(saved, sheet="Pivot", config=config) as batches:
        scanned = next(batches).rows[0][0]

    # Assert
    assert_package_relationships(saved)
    for cell in (scanned, reopened.worksheet("Pivot").cell("D1")):
        assert cell.type is ruxcel.CellType.LINK
        assert cell.link.url == url
    with ZipFile(BytesIO(saved)) as archive:
        assert _PIVOT_RELATIONSHIPS not in archive.namelist()
        assert len(ElementTree.fromstring(archive.read(part))) == 2


@pytest.mark.parametrize("part", _MIXED_PIVOT_RELATIONSHIPS)
@pytest.mark.parametrize("delete", [False, True], ids=["clear-sheet", "delete-table"])
def test_pivot_output_tracks_new_table_in_mixed_case_relationships(part: str, delete: bool) -> None:
    # Arrange
    package = _rename_zip_part(_sales_pivot_package(), _PIVOT_RELATIONSHIPS, part)
    book = ruxcel.Workbook.open_edit_bytes(package)
    items = ruxcel.TableSpec(header_first_row=True, name="Items")

    # Act
    book.worksheet("Pivot").write_matrix("D1", [["Item"], [10]], table=items)
    saved = book.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)
    output = reopened.worksheet("Pivot")

    # Assert
    assert_package_relationships(saved)
    assert output.table("Items").name == "Items"
    with ZipFile(BytesIO(saved)) as archive:
        assert _PIVOT_RELATIONSHIPS not in archive.namelist()
        assert len(ElementTree.fromstring(archive.read(part))) == 2

    # Act
    if delete:
        output.table("Items").delete()
    else:
        output.clear()
    removed = reopened.to_bytes()

    # Assert
    assert_package_relationships(removed)
    with ZipFile(BytesIO(removed)) as archive:
        assert "xl/tables/table2.xml" not in archive.namelist()
        assert len(ElementTree.fromstring(archive.read(part))) == (1 if delete else 0)
    assert not ruxcel.Workbook.open_edit_bytes(removed).worksheet("Pivot").tables()


@pytest.mark.parametrize("target", ["../tables/table1.xml", "../tables/table2.xml"])
def test_clear_pivot_checks_vendor_relationship_to_table(target: str) -> None:
    # Arrange
    part = "xl/worksheets/_RELS/sheet2.xml.ReLs"
    book = ruxcel.Workbook.open_edit_bytes(_sales_pivot_package())
    items = ruxcel.TableSpec(header_first_row=True, name="Items")
    book.worksheet("Pivot").write_matrix("D1", [["Item"], [10]], table=items)
    neighbor = f'<Relationship Id="rOther" Type="urn:vendor/table" Target="{target}"/>'
    package = replace_zip_part(
        _rename_zip_part(book.to_bytes(), _PIVOT_RELATIONSHIPS, part),
        part,
        lambda xml: xml.replace("</Relationships>", neighbor + "</Relationships>"),
    )
    assert_package_relationships(package)
    edited = ruxcel.Workbook.open_edit_bytes(package)

    # Act
    edited.worksheet("Pivot").clear()

    # Assert
    if target == "../tables/table2.xml":
        with pytest.raises(OSError, match="deleted Table part"):
            edited.to_bytes()
        return
    saved = edited.to_bytes()
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        (remaining,) = ElementTree.fromstring(archive.read(part))
        assert remaining.attrib == ElementTree.fromstring(neighbor).attrib


@pytest.mark.parametrize("part", [_PIVOT_CACHE_LINK, _PIVOT_RECORDS_LINK])
@pytest.mark.parametrize(("original", "replacement"), [("_rels/", "_RELS/"), (".rels", ".ReLs")])
def test_clear_pivot_removes_mixed_case_definition_relationships(
    part: str, original: str, replacement: str
) -> None:
    # Arrange
    stored = part.replace(original, replacement)
    package = _rename_zip_part(_sales_pivot_package(), part, stored)
    book = ruxcel.Workbook.open_edit_bytes(package)

    # Act
    saved = book.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    _assert_sales_pivot(saved, "Sales")
    with ZipFile(BytesIO(package)) as before, ZipFile(BytesIO(saved)) as after:
        assert after.read(stored) == before.read(stored)
        assert part not in after.namelist()

    # Act
    reopened.worksheet("Pivot").clear()
    reopened.worksheet("Report").table("Sales").delete()
    cleared = reopened.to_bytes()

    # Assert
    _assert_pivots_and_table_removed(cleared)
    _assert_pivots_and_table_removed(ruxcel.Workbook.open_edit_bytes(cleared).to_bytes())


_OTHER_PIVOT_RELATIONSHIPS = "xl/worksheets/_rels/sheet3.xml.rels"


@pytest.mark.parametrize(
    ("declared", "relationships"),
    [
        (True, _OTHER_PIVOT_RELATIONSHIPS),
        (False, _OTHER_PIVOT_RELATIONSHIPS),
        (False, "xl/worksheets/_RELS/sheet3.xml.rels"),
        (False, "xl/worksheets/_rels/sheet3.xml.ReLs"),
    ],
    ids=["declared", "relationship-only", "mixed-directory", "mixed-extension"],
)
def test_clear_pivot_keeps_shared_cache_until_last_output(
    declared: bool, relationships: str
) -> None:
    # Arrange
    package = _shared_sales_pivot_package()
    if relationships != _OTHER_PIVOT_RELATIONSHIPS:
        package = _rename_zip_part(package, _OTHER_PIVOT_RELATIONSHIPS, relationships)
    if not declared:
        package = replace_zip_part(
            package, "xl/worksheets/sheet3.xml", lambda xml: xml.replace(_PIVOT_PARTS, "")
        )
    edited = ruxcel.Workbook.open_edit_bytes(package)
    _rename_table(edited.worksheet("Report").table("Sales"), "Revenue", "Sales2")

    # Act / Assert
    with pytest.raises(ValueError, match="Pivot source or output"):
        edited.worksheet("Other").insert_rows(2)

    # Act
    edited.worksheet("Pivot").clear()
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for data in (saved, edited.to_bytes(), reopened.to_bytes()):
        _assert_sales_pivot(data, "Sales2")
        with ZipFile(BytesIO(package)) as before, ZipFile(BytesIO(data)) as after:
            assert "xl/pivotTables/pivotTable1.xml" not in after.namelist()
            assert "xl/pivotTables/_rels/pivotTable1.xml.rels" not in after.namelist()
            for part in (
                relationships,
                "xl/pivotTables/pivotTable2.xml",
                "xl/pivotTables/_rels/pivotTable2.xml.rels",
                "xl/pivotCache/pivotCacheRecords1.xml",
            ):
                assert after.read(part) == before.read(part)

    # Act / Assert
    report = reopened.worksheet("Report")
    _assert_pivot_source_protected(edited.worksheet("Report"), "Sales2")
    _assert_pivot_source_protected(report, "Sales2")
    with pytest.raises(ValueError, match="Pivot source or output"):
        reopened.worksheet("Other").insert_rows(2)

    # Act
    reopened.worksheet("Other").clear()
    report.clear()
    cleared = reopened.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(cleared).to_bytes()

    # Assert
    for data in (cleared, reopened.to_bytes(), repeated):
        _assert_pivots_and_table_removed(data)


@pytest.mark.parametrize("paired", [False, True], ids=["empty", "paired"])
def test_clear_renamed_pivot_source_after_clearing_output(paired: bool) -> None:
    # Arrange
    part = "xl/_rels/workbook.xml.rels"
    target = 'Target="pivotCache/pivotCacheDefinition1.xml"'

    def vary_relationships(xml: str) -> str:
        if paired:
            xml = xml.replace(f"{target}/>", f"{target}></Relationship>")
        return xml.replace(
            "</Relationships>",
            '<Relationship Id="rIdExternal" TargetMode="External" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink" '
            f"{target}/></Relationships>",
        )

    package = replace_zip_part(_sales_pivot_package(), part, vary_relationships)
    with ZipFile(BytesIO(package)) as archive:
        original = ElementTree.fromstring(archive.read(part))
        expected = {item.attrib["Id"]: item.attrib for item in original}
        del expected["rId99"]
    edited = ruxcel.Workbook.open_edit_bytes(package)
    report = edited.worksheet("Report")
    _rename_table(report.table("Sales"), "Revenue")
    edited.worksheet("Pivot").clear()

    # Act
    report.clear()
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for sheet in (report, restored, reopened.worksheet("Report")):
        assert sheet.tables() == []
        assert sheet.cell("A2").type is ruxcel.CellType.EMPTY
    for data in (saved, reopened.to_bytes()):
        _assert_pivots_and_table_removed(data)
        with ZipFile(BytesIO(data)) as archive:
            remaining = ElementTree.fromstring(archive.read(part))
            assert {item.attrib["Id"]: item.attrib for item in remaining} == expected
            workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
            assert workbook.find("{*}pivotCaches") is None


def test_open_edit_marks_pivot_cache_for_refresh() -> None:
    # Arrange
    package = _sales_pivot_package()
    with ZipFile(BytesIO(package)) as archive:
        expected_records = archive.read("xl/pivotCache/pivotCacheRecords1.xml")
        expected_table = archive.read("xl/pivotTables/pivotTable1.xml")
    edited = ruxcel.Workbook.open_edit_bytes(package)
    table = edited.worksheet("Report").table("Sales")
    invalid = table.spec
    invalid.range = "A1:A3"

    # Act
    with pytest.raises(ValueError, match="Pivot source"):
        table.apply_spec(invalid)
    invalid = table.spec
    invalid.headers = ["Revenue"]
    with pytest.raises(ValueError, match="Pivot source"):
        table.apply_spec(invalid)
    invalid = table.spec
    invalid.column_formats = {"Sales": "0.00"}
    with pytest.raises(ValueError, match="Pivot source"):
        table.apply_spec(invalid)
    with pytest.raises(ValueError, match="Pivot source Table"):
        edited.worksheet("Report").clear()

    # Assert
    assert table.name == "Sales"

    # Act
    renamed = table.spec
    renamed.name = "Revenue"
    table.apply_spec(renamed)
    saved = edited.to_bytes()
    no_op = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()
    repeated = edited.to_bytes()

    # Assert
    for result in (saved, no_op, repeated):
        assert_package_relationships(result)
        with ZipFile(BytesIO(result)) as archive:
            assert {
                "xl/pivotCache/pivotCacheDefinition1.xml",
                "xl/pivotCache/pivotCacheRecords1.xml",
                "xl/pivotTables/pivotTable1.xml",
            } <= set(archive.namelist())
            pivot = archive.read("xl/pivotCache/pivotCacheDefinition1.xml")
            table_xml = archive.read("xl/tables/table1.xml")
            workbook_xml = archive.read("xl/workbook.xml")
            pivot_sheet = archive.read("xl/worksheets/sheet2.xml")
            assert archive.read("xl/pivotCache/pivotCacheRecords1.xml") == expected_records
            assert archive.read("xl/pivotTables/pivotTable1.xml") == expected_table
        assert b'<pivotCache cacheId="1" r:id="rId99"/>' in workbook_xml
        assert b'<pivotTablePart r:id="rId1"/>' in pivot_sheet
        assert b'refreshOnLoad="1"' in pivot
        assert b'name="Revenue"' in pivot
        assert b'displayName="Revenue"' in table_xml
        assert (
            b'<sortState ref="A2:A2"><sortCondition ref="A2:A2" descending="1"/></sortState>'
            in table_xml
        )


def _range_pivot_package() -> bytes:
    source = ruxcel.Workbook.new()
    data = source.add_worksheet("Data")
    data.write_matrix("A5", [["Amount"], [42]])
    output = source.add_worksheet("Pivot")
    output.write("A4", text="Total")
    output.write("B7", number=42)
    package = _with_pivot_package(
        source.to_bytes(), source='sheet="Data" ref="A5:A6"', output_sheet=2
    )
    return replace_zip_part(
        package, "xl/pivotTables/pivotTable1.xml", lambda xml: xml.replace("A1:B4", "A4:B7")
    )


def _assert_range_pivot(original: bytes, saved: bytes, location: str, amount: int = 42) -> None:
    assert_package_relationships(saved)
    with ZipFile(BytesIO(original)) as before, ZipFile(BytesIO(saved)) as after:
        for part in (
            _PIVOT_RELATIONSHIPS,
            _PIVOT_CACHE_LINK,
            _PIVOT_RECORDS_LINK,
            "xl/pivotCache/pivotCacheRecords1.xml",
        ):
            assert before.read(part) == after.read(part)
        cache = ElementTree.fromstring(after.read("xl/pivotCache/pivotCacheDefinition1.xml"))
        source = cache.find("{*}cacheSource/{*}worksheetSource")
        assert source is not None
        assert source.attrib == {"sheet": "Data", "ref": "A5:A6"}
        assert cache.get("refreshOnLoad") == "1"
        pivot = ElementTree.fromstring(after.read("xl/pivotTables/pivotTable1.xml"))
        area = pivot.find("{*}location")
        assert area is not None
        assert area.attrib == {
            "ref": location,
            "firstHeaderRow": "1",
            "firstDataRow": "2",
            "firstDataCol": "1",
        }
        data = ElementTree.fromstring(after.read("xl/worksheets/sheet1.xml"))
        output = ElementTree.fromstring(after.read("xl/worksheets/sheet2.xml"))
        end = location.split(":")[1]
        assert data.findtext(".//{*}c[@r='A6']/{*}v") == str(amount)
        assert output.findtext(f".//{{*}}c[@r='{end}']/{{*}}v") == "42"


@pytest.mark.parametrize("row", [1, 5, 6], ids=["above", "first", "inside"])
@pytest.mark.parametrize("header", [False, True], ids=["insert", "add-table"])
def test_pivot_range_source_rejects_row_insertion(row: int, header: bool) -> None:
    # Arrange
    package = _range_pivot_package()
    book = ruxcel.Workbook.open_edit_bytes(package)
    data = book.worksheet("Data")

    # Act / Assert
    if header:
        with pytest.raises(ValueError, match="Pivot source"):
            data.add_table(f"D{row}:D{row}", ruxcel.TableSpec(headers=["Region"]))
    else:
        with pytest.raises(ValueError, match="Pivot source"):
            data.insert_rows(row)

    # Assert
    assert data.tables() == []
    assert data.cell(f"D{row}").value == ""
    assert data.cell("A5").value == "Amount"
    assert data.cell("A6").number == 42
    saved = book.to_bytes()
    _assert_range_pivot(package, saved, "A4:B7")
    restored = ruxcel.Workbook.open_edit_bytes(saved).worksheet("Data")
    assert restored.tables() == []
    assert restored.cell("A5").value == "Amount"
    assert restored.cell("A6").number == 42


def test_pivot_range_source_allows_value_edit_and_rows_below() -> None:
    # Arrange
    package = _range_pivot_package()
    book = ruxcel.Workbook.open_edit_bytes(package)
    data = book.worksheet("Data")

    # Act
    data.write("A6", number=51)
    data.write("A7", text="Below")
    book.commit()
    data.insert_rows(7)
    saved = book.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for sheet in (data, reopened.worksheet("Data")):
        assert sheet.cell("A6").number == 51
        assert sheet.cell("A8").value == "Below"
    _assert_range_pivot(package, saved, "A4:B7", amount=51)


def test_pivot_output_tracks_repeated_row_insertion() -> None:
    # Arrange
    package = _range_pivot_package()
    book = ruxcel.Workbook.open_edit_bytes(package)
    output = book.worksheet("Pivot")

    # Act
    output.insert_rows(1, count=2)
    book.commit()
    output.insert_rows(6)
    book.commit()
    saved = book.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for sheet in (output, reopened.worksheet("Pivot")):
        assert sheet.cell("A7").value == "Total"
        assert sheet.cell("B10").number == 42
        with pytest.raises(ValueError, match="Pivot source or output"):
            sheet.insert_rows(10)
    for data in (saved, book.to_bytes(), reopened.to_bytes()):
        _assert_range_pivot(package, data, "A7:B10")


def test_add_table_moves_only_one_pivot_output_with_shared_cache() -> None:
    # Arrange
    package = _shared_sales_pivot_package()
    book = ruxcel.Workbook.open_edit_bytes(package)
    report = book.worksheet("Report")
    other = book.worksheet("Other")

    # Act
    report.insert_rows(1)
    book.commit()
    other.add_table("A1:A2", ruxcel.TableSpec(name="Labels", headers=["Region"]))
    book.commit()
    saved = book.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for current in (book, reopened):
        source = current.worksheet("Report").table("Sales")
        assert source.spec.range == "A2:A3"
        assert current.worksheet("Other").cell("A3").number == 2
        with pytest.raises(ValueError, match="Pivot source Table"):
            source.delete()
        with pytest.raises(ValueError, match="Pivot source or output"):
            current.worksheet("Other").insert_rows(5)
        with pytest.raises(ValueError, match="Pivot source or output"):
            current.worksheet("Pivot").insert_rows(2)
    _assert_sales_pivot(saved, "sales")
    with ZipFile(BytesIO(package)) as before, ZipFile(BytesIO(saved)) as after:
        fixed = "xl/pivotTables/pivotTable1.xml"
        assert after.read(fixed) == before.read(fixed)
        moved = ElementTree.fromstring(after.read("xl/pivotTables/pivotTable2.xml"))
        assert moved.find("{*}location[@ref='D2:E5']") is not None


@pytest.mark.parametrize("repeat", [False, True], ids=["insert", "template"])
def test_pivot_output_insertion_checks_empty_last_row(repeat: bool) -> None:
    # Arrange
    package = replace_zip_part(
        _range_pivot_package(),
        "xl/pivotTables/pivotTable1.xml",
        lambda xml: xml.replace("A4:B7", "A4:B1048576"),
    )
    book = ruxcel.Workbook.open_edit_bytes(package)
    output = book.worksheet("Pivot")
    output.write_column("A1", ["{{#rows}}", "Item", "{{/rows}}"])
    book.commit()
    template = ruxcel.Template.compile(book)

    # Act / Assert
    if repeat:
        with pytest.raises(ValueError, match=r"Template\.render: Pivot!A4:B1048576 .*bounds"):
            template.render({"rows": [dict[str, object]()] * 4})
    else:
        with pytest.raises(ValueError, match="exceeds worksheet bounds"):
            output.insert_rows(4)

    # Assert
    assert output.cell("A4").value == "Total"
    assert output.cell("B7").number == 42


@pytest.mark.parametrize("count", [0, 1, 4], ids=["remove", "shrink", "grow"])
def test_template_rejects_moving_pivot_range_source(count: int) -> None:
    # Arrange
    package = _range_pivot_package()
    book = ruxcel.Workbook.open_edit_bytes(package)
    data = book.worksheet("Data")
    data.write_column("A1", ["{{#rows}}", "{{item.key}}", "{{/rows}}"])
    template = ruxcel.Template.compile(book)
    item = {"key": "North"}

    # Act / Assert
    with pytest.raises(ValueError, match=r"Template\.render: Data!A5:A6 .*Pivot source"):
        template.render({"rows": [item] * count})

    # Act
    unchanged = template.render({"rows": [item] * 3})

    # Assert
    assert data.cell("A5").value == "Amount"
    assert data.cell("A6").number == 42
    assert unchanged.worksheet("Data").cell("A3").value == "North"
    _assert_range_pivot(package, unchanged.to_bytes(), "A4:B7")


@pytest.mark.parametrize(
    ("count", "location", "protected_row"),
    [(0, "A1:B4", 2), (1, "A2:B5", 3), (3, "A4:B7", 7), (4, "A5:B8", 8)],
)
def test_template_moves_pivot_output(count: int, location: str, protected_row: int) -> None:
    # Arrange
    package = _range_pivot_package()
    book = ruxcel.Workbook.open_edit_bytes(package)
    book.worksheet("Pivot").write_column("A1", ["{{#rows}}", "{{item.key}}", "{{/rows}}"])
    template = ruxcel.Workbook.open_template_bytes(book.to_bytes())
    first, last = location.split(":")

    # Act
    rendered = template.render({"rows": [{"key": "North"}] * count})
    rendered.commit()
    saved = rendered.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    for current in (rendered, reopened):
        output = current.worksheet("Pivot")
        assert output.cell(first).value == "Total"
        assert output.cell(last).number == 42
        with pytest.raises(ValueError, match="Pivot source or output"):
            output.insert_rows(protected_row)
    for data in (saved, reopened.to_bytes()):
        _assert_range_pivot(package, data, location)


@pytest.mark.parametrize(
    ("sheet", "start", "area"), [("Data", "D4", "A5:A6"), ("Pivot", "D5", "A4:B7")]
)
def test_template_rejects_repeating_pivot_rows_at_equal_height(
    sheet: str, start: str, area: str
) -> None:
    # Arrange
    book = ruxcel.Workbook.open_edit_bytes(_range_pivot_package())
    book.worksheet(sheet).write_column(start, ["{{#rows}}", "Item", "Cost", "{{/rows}}"])
    template = ruxcel.Template.compile(book)

    # Act / Assert
    with pytest.raises(ValueError, match=rf"Template\.render: {sheet}!{area} .*Pivot"):
        template.render({"rows": [dict[str, object](), dict[str, object]()]})


def test_template_balanced_blocks_leave_pivot_source_in_place() -> None:
    # Arrange
    book = ruxcel.Workbook.new()
    data = book.add_worksheet("Data")
    data.write_column("A1", ["{{#sales}}", "Sale", "{{/sales}}"])
    data.write_column("A4", ["{{#fees}}", "Fee", "{{/fees}}"])
    data.write_column("A7", ["Amount", 42])
    book.add_worksheet("Pivot")
    package = _with_pivot_package(
        book.to_bytes(), source='sheet="Data" ref="A7:A8"', output_sheet=2
    )
    template = ruxcel.Workbook.open_template_bytes(package)

    # Act
    rendered = template.render(
        {"sales": [dict[str, object]()] * 4, "fees": [dict[str, object]()] * 2}
    )
    saved = rendered.to_bytes()

    # Assert
    for current in (rendered, ruxcel.Workbook.open_edit_bytes(saved)):
        sheet = current.worksheet("Data")
        assert sheet.cell("A4").value == "Sale"
        assert sheet.cell("A5").value == "Fee"
        assert sheet.cell("A7").value == "Amount"
        assert sheet.cell("A8").number == 42
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        cache = ElementTree.fromstring(archive.read("xl/pivotCache/pivotCacheDefinition1.xml"))
        assert cache.find(".//{*}worksheetSource[@ref='A7:A8']") is not None


def test_open_edit_validates_pivot_ranges_and_package() -> None:
    source = ruxcel.Workbook.new()
    data = source.add_worksheet("Data")
    data.write_matrix("A1", [["Name"], ["Ada"]])
    source.add_worksheet("Pivot")
    package = _with_pivot_package(
        source.to_bytes(), source='sheet="Data" ref="A1:A2"', output_sheet=2
    )

    edited = ruxcel.Workbook.open_edit_bytes(package)
    with pytest.raises(ValueError, match="Pivot source or output"):
        edited.worksheet("Data").insert_rows(2)
    with pytest.raises(ValueError, match="Pivot source or output"):
        edited.worksheet("Pivot").insert_rows(2)
    edited.worksheet("Pivot").clear()
    cleared = edited.to_bytes()
    with ZipFile(BytesIO(cleared)) as archive:
        assert "xl/pivotCache/pivotCacheDefinition1.xml" not in archive.namelist()
        assert "xl/pivotCache/pivotCacheRecords1.xml" not in archive.namelist()
        assert "xl/pivotTables/pivotTable1.xml" not in archive.namelist()
    assert_package_relationships(cleared)

    invalid_package = BytesIO()
    with ZipFile(BytesIO(package)) as archive, ZipFile(invalid_package, "w") as target:
        for name in archive.namelist():
            content = archive.read(name)
            if name == "[Content_Types].xml":
                content = content.replace(
                    b'PartName="/xl/pivotTables/pivotTable1.xml"',
                    b'PartName="/xl/pivotTables/missing.xml"',
                )
            target.writestr(name, content)
    with pytest.raises(OSError, match="invalid Pivot package"):
        ruxcel.Workbook.open_edit_bytes(invalid_package.getvalue())


def test_template_render_preserves_opened_package_origin() -> None:
    source = ruxcel.Workbook.new()
    data = source.add_worksheet("Data")
    data.write("A1", text="{{ root.name }}")
    source.add_worksheet("Pivot")
    template = ruxcel.Template.compile(
        ruxcel.Workbook.open_edit_bytes(
            _with_pivot_package(
                source.to_bytes(), source='sheet="Data" ref="A1:A1"', output_sheet=2
            )
        )
    )

    rendered = template.render({"name": "Ada"}).to_bytes()

    assert ruxcel.Workbook.open_read_bytes(rendered).worksheet("Data").cell("A1").value == "Ada"
    with ZipFile(BytesIO(rendered)) as archive:
        assert "xl/pivotCache/pivotCacheDefinition1.xml" in archive.namelist()
        assert "xl/pivotCache/pivotCacheRecords1.xml" in archive.namelist()
        assert "xl/pivotTables/pivotTable1.xml" in archive.namelist()
    assert_package_relationships(rendered)


def _assert_rendered_batch(report: ruxcel.Worksheet, name: str, total: int) -> None:
    assert report.cell("A1").value == name
    font = report.cell("A1").style.font
    assert font is not None
    assert font.bold is True
    assert report.cell("A2").value == name
    assert report.cell("B1").number == total
    assert report.cell("B2").number == 5
    assert report.cell("C1").number == report.cell("C2").number == 7


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("commit", [False, True], ids=["pending", "committed"])
def test_template_snapshots_batch_writes_and_styles(opened: bool, commit: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    if opened:
        sheet.write("A1", text="old")
        source.add_worksheet("Pivot")
        package = _with_pivot_package(
            source.to_bytes(), source='sheet="Data" ref="A1:A1"', output_sheet=2
        )
        source = ruxcel.Workbook.open_edit_bytes(package)
        sheet = source.worksheet("Data")

    sheet.write_row("A1", ["{{ root.name }}"])
    sheet.range("A1:A1").set_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    sheet.write_row("A2", ["{{ root.name }}"])
    sheet.write_matrix("B1", [["{{ root.total }}"], [5]])
    sheet.range("C1:C2").fill(7)
    if commit:
        source.commit()

    # Act
    template = ruxcel.Template.compile(source)
    first = template.render({"name": "Ada", "total": 42})
    sheet.write("A1", text="changed", style=ruxcel.Style.default())
    sheet.range("B1:C2").fill(0)
    second = template.render({"name": "Bob", "total": 43})

    # Assert
    for result, name, total in ((first, "Ada", 42), (second, "Bob", 43)):
        _assert_rendered_batch(result.worksheet("Data"), name, total)
        data = result.to_bytes()
        reopened = ruxcel.Workbook.open_read_bytes(data)
        _assert_rendered_batch(reopened.worksheet("Data"), name, total)

        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            if opened:
                assert "xl/pivotTables/pivotTable1.xml" in archive.namelist()
                assert "xl/pivotCache/pivotCacheDefinition1.xml" in archive.namelist()
                assert "xl/pivotCache/pivotCacheRecords1.xml" in archive.namelist()
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            styles = ElementTree.fromstring(archive.read("xl/styles.xml"))
        cells = {cell.attrib["r"]: cell for cell in xml.findall(".//{*}c")}
        assert cells["B1"].findtext("{*}v") == str(total)
        cell_format = styles.findall("{*}cellXfs/{*}xf")[int(cells["A1"].attrib["s"])]
        xml_font = styles.findall("{*}fonts/{*}font")[int(cell_format.attrib["fontId"])]
        assert xml_font.find("{*}b") is not None


def test_template_commits_only_the_snapshot() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_row("A1", ["{{ root.name }}"])

    # Act
    template = ruxcel.Template.compile(source)
    report = template.render({"name": "Ada"}).worksheet("Data")
    report.insert_rows(1)

    # Assert
    assert report.cell("A2").value == "Ada"

    # Act / Assert
    with pytest.raises(ValueError, match="commit"):
        sheet.insert_rows(1)
    assert sheet.cell("A1").value == "{{ root.name }}"

    fresh = template.render({"name": "Bob"}).worksheet("Data")
    fresh.write_row("A2", ["Total"])
    with pytest.raises(ValueError, match="commit"):
        fresh.insert_rows(1)
    assert fresh.cell("A1").value == "Bob"
    assert fresh.cell("A2").value == "Total"


@pytest.mark.parametrize("commit", [False, True])
def test_template_insert_rows_keeps_patched_source_style(commit: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A2", text="old", style=ruxcel.Style(font=ruxcel.Font(bold=True)))
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")
    report.write_row("A2", ["{{ root.name }}"])
    report.range("A2:A2").patch_style(ruxcel.Style(number_format="0.000"))
    if commit:
        edited.commit()

    # Act
    rendered = ruxcel.Template.compile(edited).render({"name": "Ada"})
    result = rendered.worksheet("Report")
    result.insert_rows(1)
    moved = result.cell("A3")
    old_font = result.cell("A2").style.font
    output = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert old_font is not None
    assert old_font.bold is False
    for cell in moved, restored.cell("A3"):
        assert cell.value == "Ada"
        assert cell.style.font is not None
        assert cell.style.font.bold is True
        assert cell.style.number_format == "0.000"
    assert_package_relationships(output)
    assert _xml_values_formats_and_bold(output)["A3"][1:] == ("0.000", True)


def test_template_insert_rows_applies_pending_patch_after_inheriting_edited_style() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A2", number=7, style=ruxcel.Style(number_format="0.0000"))
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    sheet = edited.worksheet("Report")
    sheet.cell("A2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    sheet.range("A2:A2").patch_style(ruxcel.Style(number_format="0.000"))
    rendered = ruxcel.Template.compile(edited).render({})
    result = rendered.worksheet("Report")

    # Act
    result.insert_rows(2, count=2, format_from="below")
    immediate = result.cell("A2").style
    output = rendered.to_bytes()

    # Assert
    assert immediate.font is not None
    assert immediate.font.bold is True
    assert immediate.number_format == "0.000"
    assert_package_relationships(output)
    assert _xml_values_formats_and_bold(output) == {
        "A2": (None, "0.000", True),
        "A3": (None, "0.000", True),
        "A4": ("7", "0.000", True),
    }


@pytest.mark.parametrize("format_from", ["above", "below"])
def test_template_styles_follow_repeated_and_inserted_rows(
    format_from: Literal["above", "below"],
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_matrix(
        "A1",
        [
            ["Start", 0],
            ["{{#items}}", None],
            ["{{ item.name }}", 1],
            ["Fee", 2],
            ["{{/items}}", None],
            ["End", 3],
        ],
    )
    sheet.range("B1:B6").set_style(ruxcel.Style(number_format="0.000"))
    sheet.range("B2:B2").set_style(ruxcel.Style(number_format="0.00"))
    sheet.range("B3:B3").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    template = ruxcel.Template.compile(source)
    items = [{"name": "Ada"}, {"name": "Bob"}, {"name": "Cal"}]

    # Act
    result = template.render({"items": items})
    report = result.worksheet("Data")
    report.insert_rows(3, format_from=format_from)
    report.write_row("B3", [7])
    report.write("B5", number=8)
    data = result.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Data")

    # Assert
    assert restored.cell("A9").value == "End"
    assert restored.cell("B3").number == 7
    assert restored.cell("B5").number == 8
    bold_rows = {2, 5, 7}
    if format_from == "above":
        bold_rows.add(3)
    for row in range(1, 10):
        style = restored.cell(f"B{row}").style
        assert style.number_format == "0.000"
        assert style.font is not None
        assert style.font.bold == (row in bold_rows)
    assert_package_relationships(data)


def test_template_rejects_moving_a_style_past_the_last_row() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    sheet.range("B1048576:B1048576").set_style(ruxcel.Style(number_format="0.000"))
    template = ruxcel.Template.compile(source)
    items = [{"name": "Ada"}] * 3

    # Act / Assert
    with pytest.raises(ValueError, match="worksheet bounds"):
        template.render({"items": [*items, {"name": "Bob"}]})

    report = template.render({"items": items}).worksheet("Data")
    with pytest.raises(ValueError, match="worksheet bounds"):
        report.insert_rows(1)
    assert report.cell("A1").value == "Ada"
    assert report.cell("B1048576").style.number_format == "0.000"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("insert", [False, True], ids=["direct", "insert_rows"])
def test_template_ignores_overwritten_formula_after_table_sort(opened: bool, insert: bool) -> None:
    # Arrange
    book = ruxcel.Workbook.new()
    book.add_worksheet("Data").write_column("A2", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    book.add_worksheet("Other").write_matrix(
        "A1", [["Rank", "Note"], [2, ruxcel.Formula("=Data!A3", 7)], [1, "keep"]]
    )
    book.commit()
    if opened:
        book = ruxcel.Workbook.open_edit_bytes(book.to_bytes())
    data = book.worksheet("Data")
    other = book.worksheet("Other")
    if insert:
        data.insert_rows(2)
        book.commit()
    first = 3 if insert else 2
    spec = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey("Rank")])
    other.add_table("A1:B3", spec)
    context = {"items": [{"name": "Ada"}]}
    assert other.cell("B2").value == "keep"
    moved = other.cell("B3").formula
    assert moved.expression == f"=Data!A{first + 1}"
    assert moved.cached_value == 7
    with pytest.raises(ValueError, match=rf"Data!{first}:{first + 2}.*formula"):
        ruxcel.Template.compile(book).render(context)

    # Act
    other.write("B3", text="replaced")
    rendered = ruxcel.Template.compile(book).render(context)
    restored = ruxcel.Workbook.open_read_bytes(rendered.to_bytes())

    # Assert
    assert data.cell(f"A{first}").value == "{{#items}}"
    for current in rendered, restored:
        assert current.worksheet("Data").cell(f"A{first}").value == "Ada"
        sorted_sheet = current.worksheet("Other")
        assert sorted_sheet.cell("B2").value == "keep"
        assert sorted_sheet.cell("B3").value == "replaced"


def test_template_renders_scalar_placeholders() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", text="{{ root.customer.name }}")
    worksheet.write("A2", text="Total: {{ root.amount }}")
    worksheet.write("A3", text="{{ root.amount }}")
    template = ruxcel.Template.compile(source)

    # Act
    rendered = template.render({"customer": {"name": "Ada"}, "amount": 7, "unused": True})

    # Assert
    result = rendered.worksheet("Report")
    assert result.cell("A1").value == "Ada"
    assert result.cell("A2").value == "Total: 7"
    assert result.cell("A3").number == 7
    assert source.worksheet("Report").cell("A3").value == "{{ root.amount }}"
    with pytest.raises(ValueError, match="missing path"):
        template.render({"customer": {"name": "Ada"}})


def _report_template(
    source: ruxcel.Workbook,
    opened: bool,
    *,
    render_formulas: bool = False,
) -> ruxcel.Template:
    if opened:
        return ruxcel.Workbook.open_template_bytes(
            source.to_bytes(), render_formulas=render_formulas
        )
    return ruxcel.Template.compile(source, render_formulas=render_formulas)


@pytest.mark.parametrize("zone", [None, UTC], ids=["naive", "utc"])
def test_template_datetime_uses_workbook_timezone(zone: timezone | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone="Europe/Moscow"))
    sheet = workbook.add_worksheet("Report")
    moment = datetime(2026, 1, 1, 22, tzinfo=zone)
    sheet.write("A1", datetime=moment)
    sheet.write_row("B1", ["{{ root.when }}", "at {{ root.when }}"])
    sheet.write("A2", text="{{#items}}")
    sheet.write("A3", text="{{ item.when }}")
    sheet.write("A4", text="{{/items}}")
    template = ruxcel.Template.compile(workbook)
    expected = datetime.combine(date(2026, 1, 2), time(1))

    # Act
    rendered = template.render({"when": moment, "items": [{"when": moment}]})
    saved = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    for current in rendered.worksheet("Report"), restored:
        for address in ("A1", "B1", "A2"):
            assert current.cell(address).datetime == expected
        assert current.cell("C1").type is ruxcel.CellType.TEXT
        assert current.cell("C1").value == f"at {moment.isoformat()}"
    xml = _xml_values_formats_and_bold(saved)
    for address in ("A1", "B1", "A2"):
        serial = xml[address][0]
        assert serial is not None
        assert float(serial) == 46024 + 1 / 24


@pytest.mark.parametrize("placeholder", ["root", "item"])
def test_template_datetime_overflow_keeps_source(placeholder: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone="Europe/Moscow"))
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", text="{{ root.when }}")
    sheet.write("A2", text="{{#items}}")
    sheet.write("B3", text="{{ item.when }}")
    sheet.write("A4", text="{{/items}}")
    template = ruxcel.Template.compile(workbook)
    moment = datetime(2026, 1, 1, 22, tzinfo=UTC)
    valid = {"when": moment}
    invalid = {"when": datetime.combine(date.max, time(22))}
    root = invalid if placeholder == "root" else valid
    item = invalid if placeholder == "item" else valid
    address = "A1" if placeholder == "root" else "B3"

    # Act
    with pytest.raises(ValueError, match=r"datetime is out of range") as error:
        template.render({**root, "items": [item]})
    rendered = template.render({**valid, "items": [valid]}).worksheet("Report")

    # Assert
    assert str(error.value) == f"Template.render: Report!{address}: datetime is out of range"
    assert sheet.cell("A1").value == "{{ root.when }}"
    assert sheet.cell("B3").value == "{{ item.when }}"
    assert (
        rendered.cell("A1").datetime
        == rendered.cell("B2").datetime
        == datetime.combine(date(2026, 1, 2), time(1))
    )


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
@pytest.mark.parametrize(
    ("invalid", "error"),
    [(float("inf"), ValueError), (10**18 + 1, ValueError), (object(), TypeError)],
    ids=["infinite", "precision", "unsupported"],
)
def test_template_scalar_errors_name_source(
    opened: bool, invalid: Hashable, error: type[ValueError] | type[TypeError]
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A2", text="{{ root.n }}")
    sheet.write("A3", text="{{#items}}")
    sheet.write("B4", text="{{ item.n }}")
    sheet.write("A5", text="{{/items}}")
    template = _report_template(workbook, opened)

    # Act
    with pytest.raises(error) as root_error:
        template.render({"n": invalid, "items": []})
    with pytest.raises(error) as item_error:
        template.render({"n": 7, "items": [{"n": invalid}]})
    result = template.render({"n": 7, "items": [{"n": 8}]}).worksheet("Report")

    # Assert
    assert str(root_error.value).startswith("Template.render: Report!A2: ")
    assert str(item_error.value).startswith("Template.render: Report!B4: ")
    assert result.cell("A2").number == 7
    assert result.cell("B3").number == 8


@pytest.fixture(params=[None, "NA", "NaT"])
def missing_scalar(request: pytest.FixtureRequest) -> Hashable | None:
    if request.param is None:
        return None
    sentinel: Hashable = getattr(pytest.importorskip("pandas"), request.param)
    return sentinel


class _TemplateCell(NamedTuple):
    kind: ruxcel.CellType
    value: str
    number_format: str | None = "General"
    bold: bool | None = False
    expression: str | None = None
    cache: str | float | bool | ruxcel.ExcelError | None = None


def _report_round_trip(
    rendered: ruxcel.Workbook,
    *addresses: str,
) -> tuple[bytes, tuple[dict[str, _TemplateCell], ...]]:
    def snapshot(report: ruxcel.Worksheet) -> dict[str, _TemplateCell]:
        cells: dict[str, _TemplateCell] = {}
        for address in addresses:
            cell = report.cell(address)
            style = cell.style
            formula = cell.formula if cell.type is ruxcel.CellType.FORMULA else None
            cells[address] = _TemplateCell(
                cell.type,
                cell.value,
                style.number_format,
                style.font.bold if style.font is not None else None,
                formula.expression if formula is not None else None,
                formula.cached_value if formula is not None else None,
            )
        return cells

    pending = snapshot(rendered.worksheet("Report"))
    rendered.commit()
    committed = snapshot(rendered.worksheet("Report"))
    data = rendered.to_bytes()
    restored = snapshot(ruxcel.Workbook.open_read_bytes(data).worksheet("Report"))
    return data, (pending, committed, restored)


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
@pytest.mark.parametrize("bold", [False, True], ids=["plain", "bold"])
def test_template_dates_keep_formats_in_repeated_rows(opened: bool, bold: bool) -> None:
    # Arrange
    defaults = ruxcel.WorkbookDefaults(
        date="dd-mm-yyyy", datetime="dd-mm-yyyy hh:mm:ss", number="0.0"
    )
    source = ruxcel.Workbook.new(defaults=defaults)
    sheet = source.add_worksheet("Report")
    sheet.write("A1", text="{{#items}}")
    sheet.write_row("A2", ["{{ item.day }}", "{{ item.when }}", "{{ item.day }}"])
    sheet.write("A3", text="{{/items}}")
    sheet.write_row("A4", ["{{ root.day }}", "{{ root.when }}", "{{ root.n }}"])
    sheet.write("D4", text="{{ root.when }}", style=ruxcel.Style(number_format="0.000"))
    if bold:
        sheet.range("A2:B4").set_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    sheet.range("C2:C2").patch_style(ruxcel.Style(number_format="dd/mm/yyyy"))
    template = _report_template(source, opened)
    day = date(2026, 1, 1)
    midnight = datetime.combine(day, time())
    items = [{"day": day, "when": midnight}, {"day": date(2026, 1, 2), "when": None}]
    date_format = "yyyy-mm-dd" if opened else "dd-mm-yyyy"
    time_format = f"{date_format} hh:mm:ss"

    # Act
    rendered = template.render({"day": day, "when": midnight, "items": items, "n": 7})
    data, stages = _report_round_trip(
        rendered, "A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"
    )

    # Assert
    for cells in stages:
        for row in (1, 3):
            assert cells[f"A{row}"] == _TemplateCell(
                ruxcel.CellType.DATE, "2026-01-01", date_format, bold
            )
            assert cells[f"B{row}"] == _TemplateCell(
                ruxcel.CellType.DATETIME, "2026-01-01T00:00:00", time_format, bold
            )
        assert cells["A2"] == _TemplateCell(ruxcel.CellType.DATE, "2026-01-02", date_format, bold)
        assert cells["B2"] == _TemplateCell(ruxcel.CellType.EMPTY, "", "General", bold)
        assert cells["C1"] == _TemplateCell(ruxcel.CellType.DATE, "2026-01-01", "dd/mm/yyyy")
        assert cells["C2"] == _TemplateCell(ruxcel.CellType.DATE, "2026-01-02", "dd/mm/yyyy")
        assert cells["C3"] == _TemplateCell(
            ruxcel.CellType.NUMBER, "7", "General" if opened else "0.0"
        )
    assert_package_relationships(data)
    xml = _xml_values_formats_and_bold(data)
    assert xml["A1"] == ("46023", date_format, bold)
    assert xml["B3"] == ("46023", time_format, bold)
    assert xml["C2"] == ("46024", "dd/mm/yyyy", False)
    assert xml["D3"] == ("46023", "0.000", False)
    restored = ruxcel.Workbook.open_edit_bytes(data).worksheet("Report")
    assert restored.cell("A3").date == day
    assert restored.cell("B1").datetime == midnight
    assert restored.cell("D3").number == 46023


def _with_template_number_format(data: bytes, address: str, format_id: int) -> bytes:
    style_id = _xml_style_ids(data)[address]

    def set_source_format(xml: str) -> str:
        styles = ElementTree.fromstring(xml)
        xf = styles.findall("{*}cellXfs/{*}xf")[style_id]
        xf.attrib.update(numFmtId=str(format_id), quotePrefix="1", pivotButton="1")
        (custom,) = styles.findall("{*}numFmts/{*}numFmt")
        custom.attrib.update(numFmtId="164", formatCode="General")
        return ElementTree.tostring(styles, encoding="unicode")

    return replace_zip_part(data, "xl/styles.xml", set_source_format)


@pytest.mark.parametrize("format_id", [11, 20, 37, 46, 49, 164])
@pytest.mark.parametrize("patch_font", [False, True], ids=["opened", "compiled-patch"])
def test_template_preserves_source_number_format_id(format_id: int, patch_font: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", text="{{ root.when }}", style=ruxcel.Style(number_format="0.000"))
    source = _with_template_number_format(workbook.to_bytes(), "A1", format_id)
    if patch_font:
        edited = ruxcel.Workbook.open_edit_bytes(source)
        edited.worksheet("Report").range("A1:A1").patch_style(
            ruxcel.Style(font=ruxcel.Font(bold=True))
        )
        template = ruxcel.Template.compile(edited)
    else:
        template = ruxcel.Workbook.open_template_bytes(source)
    moment = datetime.combine(date(2026, 1, 1), time(12))

    # Act
    rendered = template.render({"when": moment})
    saved = rendered.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(saved)

    # Assert
    assert rendered.worksheet("Report").cell("A1").datetime == moment
    for package in saved, reopened.to_bytes():
        assert_package_relationships(package)
        styles, xf = _xml_direct_style(package, "A1")
        assert xf.get("numFmtId") == str(format_id)
        assert xf.get("quotePrefix") == xf.get("pivotButton") == "1"
        custom = styles.find("{*}numFmts/{*}numFmt[@numFmtId='164']")
        assert custom is not None
        assert custom.get("formatCode") == "General"
        cell = ruxcel.Workbook.open_read_bytes(package).worksheet("Report").cell("A1")
        assert cell.type is ruxcel.CellType.NUMBER
        assert cell.number == 46023.5
        assert _cell_font(cell).bold is patch_font


@pytest.mark.parametrize("format_id", [11, 20, 37, 46, 49, 164])
@pytest.mark.parametrize("temporary", [None, "0.000", "General"])
def test_template_preserves_source_xf_after_removing_table_format(
    format_id: int, temporary: str | None
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    spec = ruxcel.TableSpec(
        name="Events",
        headers=["Date"],
        column_formats={"Date": "General"} if temporary is None else {},
    )
    sheet.write_matrix("A1", [["{{ root.when }}"]], table=spec)
    sheet.cell("A2").set_style(ruxcel.Style(number_format="0.000"))
    source = _with_template_number_format(workbook.to_bytes(), "A2", format_id)
    edited = ruxcel.Workbook.open_edit_bytes(source)
    report = edited.worksheet("Report")
    table = report.table("Events")
    updated = table.spec
    if temporary is not None:
        updated.column_formats = {"Date": temporary}
        table.apply_spec(updated)
    report.cell("A2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    updated.column_formats = {}
    values = {"when": datetime.combine(date(2026, 1, 1), time(12))}

    # Act
    table.apply_spec(updated)
    serialized = edited.to_bytes()
    compiled = ruxcel.Template.compile(edited).render(values).to_bytes()
    opened = ruxcel.Workbook.open_template_bytes(serialized).render(values).to_bytes()

    # Assert
    for package in serialized, compiled, opened:
        assert_package_relationships(package)
        _, xf = _xml_direct_style(package, "A2")
        assert xf.get("numFmtId") == str(format_id)
        assert xf.get("quotePrefix") == xf.get("pivotButton") == "1"
    for package in compiled, opened:
        cell = ruxcel.Workbook.open_read_bytes(package).worksheet("Report").cell("A2")
        assert cell.number == 46023.5
        assert _cell_font(cell).bold is True


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
def test_compiled_template_keeps_explicit_general(opened: bool) -> None:
    # Arrange
    general = ruxcel.Style(number_format="General")
    named = {"serial": general}
    workbook = ruxcel.Workbook.new(named_styles=named)
    sheet = workbook.add_worksheet("Report")
    sheet.write_row("A1", ["{{ root.day }}"] * 5)
    sheet.range("A1:B1").set_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes(), named_styles=named)
        sheet = workbook.worksheet("Report")
    sheet.range("B1:B1").patch_style(general)
    sheet.cell("C1").set_style(ruxcel.Style(number_format=None))
    sheet.set_named_style("D1", "serial")
    sheet.cell("E1").set_style(ruxcel.Style.default())
    sheet.write("F1", text="{{ root.day }}", style=general)
    day = date(2026, 1, 1)

    # Act
    template = ruxcel.Template.compile(workbook)
    rendered = template.render({"day": day})
    rendered.commit()
    saved = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert_package_relationships(saved)
    assert restored.cell("A1").date == day
    assert _cell_font(restored.cell("A1")).bold is True
    assert _cell_font(restored.cell("B1")).bold is True
    for address in ("B1", "C1", "D1", "E1", "F1"):
        assert rendered.worksheet("Report").cell(address).style.number_format == "General"
        assert _number_and_format(restored.cell(address)) == (46023, "General")
        _, xf = _xml_direct_style(saved, address)
        assert xf.get("numFmtId") == "0"


def test_template_explicit_general_without_styles_part() -> None:
    # Arrange
    workbook = ruxcel.Workbook.open_edit_bytes(_without_styles_part())
    sheet = workbook.worksheet("Sales")
    sheet.write("B2", text="{{ root.day }}", style=ruxcel.Style(number_format="General"))
    template = ruxcel.Template.compile(workbook)

    # Act
    rendered = template.render({"day": date(2026, 1, 1)})
    saved = rendered.to_bytes()

    # Assert
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        assert "xl/styles.xml" not in archive.namelist()
    assert ruxcel.Workbook.open_read_bytes(saved).worksheet("Sales").cell("B2").number == 46023


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
def test_template_respects_general_table_column_without_restoring_overrides(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(date="dd/mm/yyyy"))
    sheet = workbook.add_worksheet("Report")
    formats = {"Date": "General", "When": "General", "Serial": "0.000"}
    spec = ruxcel.TableSpec(
        name="Events", headers=["Date", "When", "Serial"], column_formats=formats
    )
    row = ["{{ root.day }}", "{{ root.when }}", "{{ root.day }}"]
    sheet.write_matrix("B2", [row, row], table=spec)
    sheet.cell("C3").patch_style(ruxcel.Style(number_format="dd/mm/yyyy hh:mm:ss"))
    sheet.cell("B4").clear()
    sheet.write("B4", text="{{ root.day }}")
    sheet.range("D3:D4").clear()
    sheet.write("D3", text="{{ root.day }}")
    sheet.write("B5", text="{{ root.day }}")
    table = sheet.table("Events")
    renamed = table.spec
    renamed.name = "Renamed"
    table.apply_spec(renamed)
    template = _report_template(workbook, opened)
    date_format = "yyyy-mm-dd" if opened else "dd/mm/yyyy"
    day = date(2026, 1, 1)
    moment = datetime.combine(day, time(12))

    # Act
    rendered = template.render({"day": day, "when": moment})
    saved = rendered.to_bytes()
    restored = ruxcel.Workbook.open_edit_bytes(saved).worksheet("Report")

    # Assert
    assert_package_relationships(saved)
    assert _number_and_format(restored.cell("B3")) == (46023, "General")
    assert _number_and_format(restored.cell("C4")) == (46023.5, "General")
    for current in rendered.worksheet("Report"), restored:
        assert current.table("Renamed").spec.column_formats == formats
        assert current.cell("C3").datetime == moment
        assert current.cell("C3").style.number_format == "dd/mm/yyyy hh:mm:ss"
        for address in ("B4", "D3", "B5"):
            assert current.cell(address).date == day
            assert current.cell(address).style.number_format == date_format
        assert current.cell("D4").type is ruxcel.CellType.EMPTY
        assert current.cell("D4").style.number_format == "General"
    for address in ("B3", "C4"):
        _, xf = _xml_direct_style(saved, address)
        assert xf.get("numFmtId") == "0"
    xml = _xml_values_formats_and_bold(saved)
    assert xml["C3"][:2] == ("46023.5", "dd/mm/yyyy hh:mm:ss")
    assert xml["B4"][:2] == xml["D3"][:2] == ("46023", date_format)


@pytest.mark.parametrize("edited", [False, True], ids=["new", "edited"])
def test_template_date_after_clearing_table_format_and_patching_font(edited: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(date="dd/mm/yyyy"))
    sheet = workbook.add_worksheet("Report")
    spec = ruxcel.TableSpec(name="Events", headers=["Date"], column_formats={"Date": "General"})
    placeholder = "{{ root.day }}"
    sheet.write_matrix("A1", [[placeholder], [placeholder]], table=spec)
    if edited:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    sheet.cell("A2").clear()
    sheet.write("A2", text=placeholder)
    sheet.range("A2:A3").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    day = date(2026, 1, 1)
    date_format = "yyyy-mm-dd" if edited else "dd/mm/yyyy"

    # Act
    compiled = ruxcel.Template.compile(workbook).render({"day": day})
    saved = compiled.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    source = workbook.to_bytes()
    opened = ruxcel.Workbook.open_template_bytes(source).render({"day": day})
    reopened = ruxcel.Workbook.open_read_bytes(opened.to_bytes()).worksheet("Report")

    # Assert
    assert compiled.worksheet("Report").cell("A2").style.number_format == date_format
    assert _xml_values_formats_and_bold(saved)["A2"] == ("46023", date_format, True)
    assert restored.cell("A2").date == day
    assert _number_and_format(restored.cell("A3")) == (46023, "General")
    # XLSX records the same number format for both cells, losing the clear history.
    for address in ("A2", "A3"):
        _, xf = _xml_direct_style(source, address)
        assert xf.get("numFmtId") == "0"
        assert _number_and_format(reopened.cell(address)) == (46023, "General")
        assert _cell_font(reopened.cell(address)).bold is True


@pytest.mark.parametrize("edited", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
def test_template_dates_after_removing_table_column_formats(edited: bool, opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    spec = ruxcel.TableSpec(
        name="Events",
        headers=["Date", "Serial", "Reset", "Direct"],
        column_formats={
            "Date": "General",
            "Serial": "0.000",
            "Reset": "General",
            "Direct": "0.000",
        },
    )
    sheet.write_matrix("A1", [["{{ root.day }}"] * 4], table=spec)
    if edited:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    sheet.cell("C2").patch_style(ruxcel.Style(number_format=None))
    sheet.cell("D2").patch_style(ruxcel.Style(number_format="0.000"))
    table = sheet.table("Events")
    updated = table.spec
    updated.column_formats = {}
    day = date(2026, 1, 1)

    # Act
    table.apply_spec(updated)
    rendered = _report_template(workbook, opened).render({"day": day})
    saved = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert_package_relationships(saved)
    xml = _xml_values_formats_and_bold(saved)
    for address in ("A2", "B2"):
        assert rendered.worksheet("Report").cell(address).style.number_format == "yyyy-mm-dd"
        assert xml[address][:2] == ("46023", "yyyy-mm-dd")
        assert restored.cell(address).date == day
    assert _number_and_format(restored.cell("D2")) == (46023, "0.000")
    assert xml["D2"][:2] == ("46023", "0.000")
    # An explicit reset is distinguishable from a plain XF 0 only before saving.
    if opened:
        assert restored.cell("C2").date == day
    else:
        assert _number_and_format(restored.cell("C2")) == (46023, "General")


def _xml_report_text(data: bytes) -> dict[str, str | None]:
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
    text: dict[str, str | None] = {}
    for cell in xml.findall(".//{*}c"):
        if cell.get("t") == "s":
            text[cell.attrib["r"]] = strings[int(cell.findtext("{*}v", ""))].findtext("{*}t")
        elif cell.get("t") == "inlineStr":
            text[cell.attrib["r"]] = cell.findtext("{*}is/{*}t")
    return text


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("A\x01B\x02", "A\x01B\x02"),
        ("item {{ root.s }}", "item A\x01B\x02"),
        ("{{ root.s }}", "A\x01B\x02"),
        ("{{{{ root.y }}}}", "{{ root.y }}"),
        ("{{ root.x }}" + "}}}}" + "{{ root.y }}", "}}7"),
        ("{{{{" + "{{ root.y }}" + "}}}}", "{{7}}"),
        ("{{ root.y }}" + "{{{{" + "{{ root.x }}", "7{{"),
        ("item {{ root.literal }}", "item {{{{ root.y }}}}"),
    ],
)
def test_template_distinguishes_escaped_braces_from_text(
    opened: bool, text: str, expected: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text=text)
    template = _report_template(workbook, opened)
    context = {"s": "A\x01B\x02", "x": None, "y": 7, "literal": "{{{{ root.y }}}}"}

    # Act
    rendered = template.render(context)
    data, stages = _report_round_trip(rendered, "A1")

    # Assert
    assert_package_relationships(data)
    for cells in stages:
        assert cells["A1"] == _TemplateCell(ruxcel.CellType.TEXT, expected)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_rejects_unescaped_closing_braces_between_placeholders(
    opened: bool,
    missing_scalar: Hashable | None,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1", text="{{ root.x }} and }} {{ root.y }}")
    malformed = _report_template(source, opened)
    sheet.write("A1", text="{{ root.x }} and }}}} {{ root.y }}")
    sheet.write("B1", text="a}}}}b")
    escaped = _report_template(source, opened)
    context = {"x": missing_scalar, "y": 7}

    # Act / Assert
    with pytest.raises(ValueError, match="malformed placeholder"):
        malformed.render(context)

    # Act
    data, stages = _report_round_trip(escaped.render(context), "A1", "B1")

    # Assert
    for cells in stages:
        assert cells["A1"] == _TemplateCell(ruxcel.CellType.TEXT, " and }} 7")
        assert cells["B1"] == _TemplateCell(ruxcel.CellType.TEXT, "a}}b")
    assert_package_relationships(data)
    assert _xml_report_text(data) == {"A1": " and }} 7", "B1": "a}}b"}


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_repeating_rows_keep_literal_placeholder_text(
    opened: bool,
    missing_scalar: Hashable | None,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    sheet.write("A1", text="{{#rows}}")
    sheet.write("A2", text="{{ item.x }}{{ item.y }}", style=style)
    sheet.write("B2", text="{{ item.y }}")
    sheet.write("A3", text="{{/rows}}")
    sheet.write("A4", text="{{ root.n }}")
    template = _report_template(source, opened)
    rows = [{"x": missing_scalar, "y": "{{ root.n }}"}, {"x": "item ", "y": "{{ root.n }}"}]

    # Act
    rendered = template.render({"rows": rows, "n": 7})
    data, stages = _report_round_trip(rendered, "A1", "B1", "A2", "B2", "A3")

    # Assert
    for cells in stages:
        assert cells["A1"] == _TemplateCell(ruxcel.CellType.TEXT, "{{ root.n }}", "0.000", True)
        assert cells["A2"] == _TemplateCell(
            ruxcel.CellType.TEXT, "item {{ root.n }}", "0.000", True
        )
        assert cells["B1"] == cells["B2"] == _TemplateCell(ruxcel.CellType.TEXT, "{{ root.n }}")
        assert cells["A3"] == _TemplateCell(ruxcel.CellType.NUMBER, "7")
    assert_package_relationships(data)
    assert _xml_report_text(data) == {
        "A1": "{{ root.n }}",
        "A2": "item {{ root.n }}",
        "B1": "{{ root.n }}",
        "B2": "{{ root.n }}",
    }


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_renders_only_original_formula_placeholders(opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1", text="{{ root.total }}")
    sheet.write("B1", formula="=LEN({{ root.n }})")
    sheet.write("B2", formula="=1+{{ root.f }}")
    sheet.write("B3", formula="{{ root.f }}+1")
    template = _report_template(source, opened, render_formulas=True)
    total = ruxcel.Formula('=LEN("{{ root.n }}")', 12)

    # Act
    rendered = template.render({"total": total, "n": None, "f": 2})
    data, stages = _report_round_trip(rendered, "A1", "B1", "B2", "B3")

    # Assert
    for cells in stages:
        assert cells["A1"].expression == '=LEN("{{ root.n }}")'
        assert cells["A1"].cache == 12
        assert cells["B1"].expression == '=LEN("")'
        assert cells["B2"].expression == "=1+2"
        assert cells["B2"].cache is None
    assert stages[-1]["B3"].expression == "=2+1"
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.findtext(".//{*}c[@r='A1']/{*}f") == 'LEN("{{ root.n }}")'
    assert xml.findtext(".//{*}c[@r='A1']/{*}v") == "12"
    assert xml.findtext(".//{*}c[@r='B1']/{*}f") == 'LEN("")'
    assert_formula_xml(xml, "B2", "1+2", "n", None)
    assert_formula_xml(xml, "B3", "2+1", "n", None)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_adjacent_missing_values_render_empty_text(opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1", text="{{ root.x }}{{ root.y }}")
    sheet.write("B1", text="keep")
    template = _report_template(source, opened)

    # Act
    rendered = template.render({"x": None, "y": None})
    data, stages = _report_round_trip(rendered, "A1")

    # Assert
    for cells in stages:
        assert cells["A1"] == _TemplateCell(ruxcel.CellType.TEXT, "")
    assert_package_relationships(data)
    assert _xml_report_text(data) == {"A1": "", "B1": "keep"}


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_missing_scalar_preserves_blank_and_formula_style(
    opened: bool,
    missing_scalar: Hashable | None,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    sheet.write("A1", text="{{ root.value }}", style=style)
    sheet.write("B1", formula="=LEN({{ root.value }})", style=style)
    template = _report_template(source, opened, render_formulas=True)

    # Act
    rendered = template.render({"value": missing_scalar})
    data, stages = _report_round_trip(rendered, "A1", "B1")
    dated = template.render({"value": date(2024, 1, 2)}).worksheet("Report")

    # Assert
    for cells in stages:
        assert cells["A1"] == _TemplateCell(ruxcel.CellType.EMPTY, "", "0.000", True)
        assert cells["B1"] == _TemplateCell(
            ruxcel.CellType.FORMULA, '=LEN("")', "0.000", True, '=LEN("")'
        )
    assert dated.cell("A1").date == date(2024, 1, 2)
    assert dated.cell("B1").formula.expression == '=LEN("2024-01-02")'
    assert sheet.cell("A1").value == "{{ root.value }}"
    assert sheet.cell("B1").formula.expression == "=LEN({{ root.value }})"
    assert_package_relationships(data)
    assert _xml_values_formats_and_bold(data) == {
        "A1": (None, "0.000", True),
        "B1": (None, "0.000", True),
    }
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.findtext(".//{*}c[@r='B1']/{*}f") == 'LEN("")'


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_missing_scalar_in_repeating_rows(
    opened: bool,
    missing_scalar: Hashable | None,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))
    sheet.write("A1", text="{{#rows}}")
    sheet.write("A2", text="{{ item.value }}", style=style)
    sheet.write("B2", text="[{{ item.value }}]", style=style)
    sheet.write("A3", text="{{/rows}}")
    template = _report_template(source, opened)
    rows = [{"value": missing_scalar}, {"value": "<NA>"}, {"value": "NaT"}]

    # Act
    rendered = template.render({"rows": rows})
    data, stages = _report_round_trip(rendered, "A1", "B1", "A2", "B2", "A3", "B3")

    # Assert
    expected = {"B1": "[]", "A2": "<NA>", "B2": "[<NA>]", "A3": "NaT", "B3": "[NaT]"}
    for cells in stages:
        assert cells["A1"] == _TemplateCell(ruxcel.CellType.EMPTY, "", "0.000", True)
        for address, text in expected.items():
            assert cells[address] == _TemplateCell(ruxcel.CellType.TEXT, text, "0.000", True)
    assert_package_relationships(data)
    assert _xml_report_text(data) == expected
    styles = _xml_values_formats_and_bold(data)
    assert styles["A1"] == (None, "0.000", True)
    for address in expected:
        assert styles[address][1:] == ("0.000", True)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_interpolates_multiple_scalars(
    opened: bool,
    missing_scalar: Hashable | None,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1", text="{{ root.x }} and {{ root.y }}")
    sheet.write("A2", text="{{ root.x }}{{ root.y }}")
    sheet.write("A3", text="{{ root.total }}")
    template = _report_template(source, opened)
    total = ruxcel.Formula("=3+4", 7)

    # Act / Assert
    with pytest.raises(ValueError, match="missing path"):
        template.render({"x": missing_scalar, "total": total})

    # Act
    addresses = ("A1", "A2", "A3")
    leading = _report_round_trip(
        template.render({"x": missing_scalar, "y": 7, "total": total}), *addresses
    )
    trailing = _report_round_trip(
        template.render({"x": 7, "y": missing_scalar, "total": total}), *addresses
    )
    complete = _report_round_trip(
        template.render({"x": date(2024, 1, 2), "y": True, "total": total}), *addresses
    )

    # Assert
    for (data, stages), separated, adjacent in (
        (leading, " and 7", "7"),
        (trailing, "7 and ", "7"),
        (complete, "2024-01-02 and TRUE", "2024-01-02TRUE"),
    ):
        for cells in stages:
            assert cells["A1"] == _TemplateCell(ruxcel.CellType.TEXT, separated)
            assert cells["A2"] == _TemplateCell(ruxcel.CellType.TEXT, adjacent)
            assert cells["A3"] == _TemplateCell(
                ruxcel.CellType.FORMULA, "=3+4", expression="=3+4", cache=7
            )
        assert_package_relationships(data)
        assert _xml_report_text(data) == {"A1": separated, "A2": adjacent}
        with ZipFile(BytesIO(data)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.findtext(".//{*}c[@r='A3']/{*}f") == "3+4"
        assert xml.findtext(".//{*}c[@r='A3']/{*}v") == "7"


def test_template_opens_from_bytes_and_renders_formula_placeholders() -> None:
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", text="{{ root.formula }}")
    worksheet.write("A2", formula="=1+{{ root.amount }}")

    template = ruxcel.Workbook.open_template_bytes(source.to_bytes())
    assert (
        template.render({"formula": ruxcel.Formula("=2+2"), "amount": 7})
        .worksheet("Report")
        .cell("A1")
        .formula.expression
        == "=2+2"
    )

    rendered = (
        ruxcel.Template.compile(source, render_formulas=True)
        .render({"formula": ruxcel.Formula("=2+2", 4), "amount": 7})
        .worksheet("Report")
    )
    assert rendered.cell("A1").formula.expression == "=2+2"
    assert rendered.cell("A1").formula.cached_value == 4
    assert rendered.cell("A2").formula.expression == "=1+7"
    unsafe = ruxcel.Workbook.new()
    unsafe_sheet = unsafe.add_worksheet("Report")
    unsafe_sheet.write("A1", formula='="{{ root.amount }}"')
    with pytest.raises(ValueError, match="string literal"):
        ruxcel.Template.compile(unsafe, render_formulas=True).render({"amount": 7})


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
def test_template_leaves_formula_placeholders_untouched_by_default(opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    expression = "=1+{{ root.amount }}"
    source.add_worksheet("Report").write("A1", formula=expression)
    if opened:
        template = ruxcel.Workbook.open_template_bytes(source.to_bytes())
    else:
        template = ruxcel.Template.compile(source)

    # Act
    rendered = template.render({"amount": 7})
    data = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data)

    # Assert
    assert_package_relationships(data)
    for book in rendered, restored:
        assert book.worksheet("Report").cell("A1").formula.expression == expression
    with ZipFile(BytesIO(data)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert sheet.findtext(".//{*}c[@r='A1']/{*}f") == "1+{{ root.amount }}"


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
def test_template_renders_link_from_context(opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A1", text="{{ root.link }}")
    template = _report_template(source, opened)
    url = "https://example.com"

    # Act
    rendered = template.render({"link": ruxcel.Link(url, "Example")})
    data = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data)

    # Assert
    assert _link_xml(data) == {"A1": (url, None)}
    for book in rendered, restored:
        cell = book.worksheet("Report").cell("A1")
        assert cell.type is ruxcel.CellType.LINK
        assert cell.value == cell.link.url == url
        assert cell.link.display_text == "Example"


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
@pytest.mark.parametrize(
    "rows",
    [
        ["{{#items}}", "Item"],
        ["Item", "{{/items}}"],
        ["{{#items}}", "Item", "{{/other}}"],
        ["{{#items}}", "{{#other}}", "Item", "{{/items}}", "{{/other}}"],
        ["{{#items}}", "{{#other}}", "Item", "{{/other}}", "{{/items}}"],
    ],
    ids=["unclosed", "unopened", "mismatched", "overlapping", "nested"],
)
def test_template_rejects_bad_markers(opened: bool, rows: list[str]) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write_column("A1", rows)
    context = {"items": [{"name": "Ada"}], "other": [{"name": "Lin"}]}

    # Act / Assert
    with pytest.raises(ValueError, match="repeating row"):
        _report_template(source, opened).render(context)


@pytest.mark.parametrize("address", ["B1", "B3"])
@pytest.mark.parametrize("linked", [False, True])
@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
def test_template_rejects_marker_beside_xml_date(address: str, linked: bool, opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Data")
    sheet.write_column("A1", ["{{#rows}}", "{{ item.n }}", "{{/rows}}"])
    sheet.write_matrix(address, [[99]])
    sheet.write_matrix(
        "A4",
        [["Value", "Label"], [2, 3], [1, 11]],
        table=ruxcel.TableSpec(header_first_row=True, name="DataTbl"),
    )
    data = _with_xml_date(source, address, linked=linked)
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    template = (
        ruxcel.Workbook.open_template_bytes(data) if opened else ruxcel.Template.compile(workbook)
    )

    # Act / Assert
    with pytest.raises(ValueError, match="marker must occupy its own row"):
        template.render({"rows": []})
    with pytest.raises(ValueError, match="marker must occupy its own row"):
        template.render({"rows": [{"n": 7}]})

    # Assert
    _assert_xml_date(workbook.to_bytes(), address)

    # Act
    workbook.worksheet("Data").cell(address).clear()
    rendered = ruxcel.Template.compile(workbook).render({"rows": [{"n": 7}]})
    saved = rendered.to_bytes()

    # Assert
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert xml.find(".//{*}hyperlink") is None
    assert xml.find(".//{*}c[@t='d']") is None
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Data")
    assert restored.cell("A1").number == 7
    assert restored.table("DataTbl").spec.range == "A2:B4"


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
def test_template_mapping_context_and_repeating_items(opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_column(
        "A1",
        ["{{ root.label }}", "{{#items}}", "{{ item.name }} / {{ root.team.name }}", "{{/items}}"],
    )
    report.write("B3", text="{{ item.cost }}")
    template = _report_template(source, opened)
    team = UserDict({"name": "Sales"})
    first = {"name": "Ada", "cost": 3}
    items = [MappingProxyType(first), UserDict({"name": "Lin", "cost": 7})]
    context = UserDict({"label": "Q1", "team": team, "items": items, "extra": []})

    # Act
    rendered = template.render(MappingProxyType(context))
    first["cost"] = 9
    team["name"] = "Purchasing"
    changed = template.render(context).worksheet("Report")
    data, stages = _report_round_trip(rendered, "A1", "A2", "A3", "B2", "B3")

    # Assert
    assert changed.cell("A2").value == "Ada / Purchasing"
    assert changed.cell("B2").number == 9
    for cells in stages:
        assert cells["A1"].value == "Q1"
        assert cells["A2"].value == "Ada / Sales"
        assert cells["A3"].value == "Lin / Sales"
        assert cells["B2"] == _TemplateCell(ruxcel.CellType.NUMBER, "3")
        assert cells["B3"] == _TemplateCell(ruxcel.CellType.NUMBER, "7")
    assert_package_relationships(data)
    assert _xml_report_text(data) == {"A1": "Q1", "A2": "Ada / Sales", "A3": "Lin / Sales"}


@pytest.mark.parametrize("proxy", [False, True], ids=["direct", "proxy"])
def test_template_mapping_reads_config_sections(proxy: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("B2", text="{{ root.team.cost }}")
    template = ruxcel.Template.compile(source)
    config = ConfigParser()
    config.read_dict({"team": {"cost": "100"}})
    context = MappingProxyType(config) if proxy else config

    # Act
    result = template.render(context)
    data, stages = _report_round_trip(result, "B2")

    # Assert
    for cells in stages:
        assert cells["B2"] == _TemplateCell(ruxcel.CellType.TEXT, "100")
    assert_package_relationships(data)
    assert _xml_report_text(data) == {"B2": "100"}


class _ChangingCosts(Mapping[str, ruxcel.Formula]):
    def __init__(self) -> None:
        self.quantity = 0

    @override
    def __getitem__(self, key: str) -> ruxcel.Formula:
        if key == "unused":
            raise AssertionError("unused placeholder value was read")
        if key != "cost":
            raise KeyError(key)
        self.quantity += 1
        return ruxcel.Formula(f"={self.quantity}*2", cached_value=self.quantity * 2)

    @override
    def __iter__(self) -> Iterator[str]:
        return iter(("cost", "unused"))

    @override
    def __len__(self) -> int:
        return 2


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
def test_template_mapping_reads_formula_and_cache_together(opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("B2", text="{{ root.team.cost }}")
    template = _report_template(source, opened)
    costs = _ChangingCosts()

    # Act
    first = template.render(UserDict({"team": costs}))
    second = template.render({"team": MappingProxyType(costs)})
    data, stages = _report_round_trip(first, "B2")

    # Assert
    for cells in stages:
        assert cells["B2"].expression == "=1*2"
        assert cells["B2"].cache == 2
    _assert_report_formula(data, "B2", "1*2", "2")
    _assert_report_formula(second.to_bytes(), "B2", "2*2", "4")
    assert report.cell("B2").value == "{{ root.team.cost }}"


@pytest.mark.parametrize("formula", [False, True], ids=["text", "formula"])
def test_template_mapping_path_errors_identify_source(formula: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    if formula:
        report.write("D5", formula="=1+{{ root.team.cost }}")
    else:
        report.write("D5", text="{{ root.team.cost }}")
    original = report.cell("D5").value
    template = ruxcel.Template.compile(source, render_formulas=True)
    team: defaultdict[str, int] = defaultdict(int)

    # Act / Assert
    for costs in team, MappingProxyType(team):
        with pytest.raises(ValueError, match=r"^Template\.render: Report!D5: missing path"):
            template.render({"team": costs})
    with pytest.raises(TypeError, match=r"^Template\.render: Report!D5: .*Mapping"):
        template.render(UserDict({"team": [("cost", 3)]}))

    # Act
    result = template.render({"team": UserDict({"cost": 3})}).worksheet("Report")

    # Assert
    assert not team
    assert result.cell("D5").value == ("=1+3" if formula else "3")
    assert report.cell("D5").value == original


def test_template_mapping_errors_allow_retry() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_column("C4", ["{{#items}}", "{{ item.cost }}", "{{/items}}"])
    template = ruxcel.Template.compile(source)
    row = UserDict({"cost": 3})

    # Act / Assert
    with pytest.raises(TypeError, match=r"Template\.render.*context"):
        template.render([("items", [row])])  # type: ignore[arg-type]  # list of pairs
    with pytest.raises(ValueError, match=r"^Template\.render: Report!4:6: missing path"):
        template.render(UserDict())
    with pytest.raises(ValueError, match=r"^Template\.render: Report!4:6: repeating rows"):
        template.render({"items": MappingProxyType(row)})
    with pytest.raises(TypeError, match=r"^Template\.render: Report!C5: .*Mapping"):
        template.render(UserDict({"items": [[("cost", 3)]]}))
    with pytest.raises(ValueError, match=r"^Template\.render: Report!C5: missing path"):
        template.render(MappingProxyType({"items": [UserDict({"number": 3})]}))

    # Act
    result = template.render(UserDict({"items": [row]})).worksheet("Report")

    # Assert
    assert result.cell("C4").number == 3
    assert report.cell("C5").value == "{{ item.cost }}"


def test_template_repeats_rows() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", text="{{#items}}")
    worksheet.write("A2", text="{{ item.name }}")
    worksheet.write("B2", text="{{ item.amount }}")
    worksheet.write("C2", link="https://example.com")
    worksheet.write("A3", text="{{/items}}")
    worksheet.write("A4", text="Total: {{ root.total }}")
    template = ruxcel.Template.compile(source)

    # Act
    rendered = template.render(
        {"items": [{"name": "Ada", "amount": 3}, {"name": "Lin", "amount": 5}], "total": 8}
    )
    single = template.render({"items": [{"name": "Ada", "amount": 3}], "total": 3})
    empty = template.render({"items": [], "total": 0})

    # Assert
    result = rendered.worksheet("Report")
    assert result.cell("A1").value == "Ada"
    assert result.cell("B1").number == 3
    assert result.cell("A2").value == "Lin"
    assert result.cell("B2").number == 5
    assert result.cell("C1").link.url == "https://example.com"
    assert result.cell("C2").link.url == "https://example.com"
    assert result.cell("A3").value == "Total: 8"
    assert single.worksheet("Report").cell("A2").value == "Total: 3"
    assert empty.worksheet("Report").cell("A1").value == "Total: 0"
    source.worksheet("Report").merge("A1:A2")
    with pytest.raises(ValueError, match="repeating rows"):
        ruxcel.Template.compile(source).render({"items": [], "total": 0})

    formula_source = ruxcel.Workbook.new()
    formula_worksheet = formula_source.add_worksheet("Report")
    formula_worksheet.write("A1", formula="=A3")
    formula_worksheet.write("A2", text="{{#items}}")
    formula_worksheet.write("A3", text="{{ item.name }}")
    formula_worksheet.write("A4", text="{{/items}}")
    with pytest.raises(ValueError, match="formula"):
        ruxcel.Template.compile(formula_source).render({"items": [{"name": "Ada"}]})


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(("item_count", "fee_count"), [(0, 4), (1, 0), (4, 1)])
def test_template_resizes_two_blocks_without_changing_other_sheets(
    opened: bool, item_count: int, fee_count: int
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_row("A1", [7, "{{ root.title }}"])
    report.write_column("A2", ["{{#items}}", "{{ item.name }}", "{{/items}}", "Between"])
    report.write("B3", text="{{ item.day }}")
    report.write("C3", link="https://example.com")
    report.write("D3", blank=True, style=ruxcel.Style(number_format="0.000"))
    report.range("A3:B3").set_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    report.write_column("A6", ["{{#fees}}", "{{ item.amount }}", "{{/fees}}", "End"])
    report.range("A7:A7").set_style(ruxcel.Style(number_format="0.00"))
    other = source.add_worksheet("Other")
    other.write("A1", number=42, style=ruxcel.Style(number_format="0.00"))
    other.write("B1", formula=ruxcel.Formula("=Report!A1", 7))
    other.write("C1", blank=True, style=ruxcel.Style(number_format="0.000"))
    template = _report_template(source, opened)
    items = [{"name": f"Item {i}", "day": date(2026, 1, i + 1)} for i in range(item_count)]
    fees = [{"amount": i + 1} for i in range(fee_count)]

    # Act
    with pytest.raises(ValueError, match="Report!A3: missing path"):
        template.render({"title": "Bad", "items": [{"day": None}], "fees": fees})
    with pytest.raises(ValueError, match=r"Report!2:4.*formula"):
        template.render({"title": ruxcel.Formula("=Report!A3"), "items": items, "fees": fees})
    rendered = template.render({"title": "First", "items": items, "fees": fees})
    output = rendered.to_bytes()
    second = template.render({"title": "Again", "items": [], "fees": []}).worksheet("Report")

    # Assert
    for book in rendered, ruxcel.Workbook.open_read_bytes(output):
        sheet = book.worksheet("Report")
        assert sheet.cell("A1").number == 7
        assert sheet.cell("B1").value == "First"
        for row, item in enumerate(items, start=2):
            assert sheet.cell(f"A{row}").value == item["name"]
            assert sheet.cell(f"B{row}").date == item["day"]
            font = sheet.cell(f"B{row}").style.font
            assert font is not None
            assert font.bold
            assert sheet.cell(f"C{row}").link.url == "https://example.com"
            assert sheet.cell(f"D{row}").style.number_format == "0.000"
        assert sheet.cell(f"A{item_count + 2}").value == "Between"
        for row, fee in enumerate(fees, start=item_count + 3):
            assert sheet.cell(f"A{row}").number == fee["amount"]
            assert sheet.cell(f"A{row}").style.number_format == "0.00"
        last = item_count + fee_count + 3
        assert sheet.cell(f"A{last}").value == "End"
        assert sheet.cell(f"A{last + 1}").value == ""
        sibling = book.worksheet("Other")
        assert sibling.cell("A1").number == 42
        assert sibling.cell("A1").style.number_format == "0.00"
        assert sibling.cell("B1").formula.expression == "=Report!A1"
        assert sibling.cell("B1").formula.cached_value == 7
        assert sibling.cell("C1").style.number_format == "0.000"
    assert_package_relationships(output)
    assert report.cell("A2").value == "{{#items}}"
    assert report.cell("A6").value == "{{#fees}}"
    assert report.cell("A9").value == "End"
    assert [second.cell(cell).value for cell in ("B1", "A2", "A3")] == ["Again", "Between", "End"]


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("header", ["{{root.name}}", "Item {{root.name}}"])
def test_template_rejects_table_header_substitution(opened: bool, header: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{item.a}}", "{{/items}}"])
    sheet.write_matrix("AA5", [[1], [2]], table=ruxcel.TableSpec(name="Items", headers=[header]))
    template = _report_template(source, opened)
    before = table_parts(source.to_bytes())

    # Act / Assert
    for name in ("Actual", "Other"):
        with pytest.raises(ValueError, match=r"Template\.render: Report!AA5: .*Table"):
            template.render({"name": name, "items": []})

    # Assert
    assert sheet.cell("AA5").value == header
    assert sheet.table("Items").spec.headers == [header]
    assert table_parts(source.to_bytes()) == before


def test_template_rejects_table_totals_label_substitution() -> None:
    # Arrange
    data = _workbook_with_table_totals(False).to_bytes()
    label = "Total {{root.name}}"
    data = replace_zip_part(
        data,
        "xl/tables/table1.xml",
        lambda xml: xml.replace('name="Name"', f'name="Name" totalsRowLabel="{label}"'),
    )
    data = replace_sheet_xml(
        data,
        lambda xml: xml.replace(
            '<c r="C4">', f'<c r="B4" t="inlineStr"><is><t>{label}</t></is></c><c r="C4">'
        ),
    )
    source = ruxcel.Workbook.open_edit_bytes(data)
    template = ruxcel.Template.compile(source)
    before = table_parts(source.to_bytes())

    # Act / Assert
    with pytest.raises(ValueError, match=r"Template\.render: Report!B4: .*Table"):
        template.render({"name": "sales"})

    # Assert
    assert source.worksheet("Report").cell("B4").value == label
    assert table_parts(source.to_bytes()) == before
    table = ElementTree.fromstring(before["xl/tables/table1.xml"])
    assert table.find(f".//{{*}}tableColumn[@totalsRowLabel='{label}']") is not None


def test_template_protects_table_totals_formula() -> None:
    # Arrange
    data = _workbook_with_table_totals(False).to_bytes()
    formula = "SUBTOTAL(109,[Sum])+{{root.extra}}"
    data = replace_zip_part(
        data,
        "xl/tables/table1.xml",
        lambda xml: xml.replace(
            'totalsRowFunction="sum"/>',
            'totalsRowFunction="custom">'
            f"<totalsRowFormula>{formula}</totalsRowFormula></tableColumn>",
        ),
    )
    data = replace_sheet_xml(data, lambda xml: xml.replace("SUBTOTAL(109,[Sum])", formula))
    template = ruxcel.Workbook.open_template_bytes(data, render_formulas=True)

    # Act / Assert
    with pytest.raises(ValueError, match=r"Template\.render: Report!C4: .*Table"):
        template.render({"extra": 7})

    # Act
    untouched = ruxcel.Workbook.open_template_bytes(data).render({})
    saved = untouched.to_bytes()

    # Assert
    parts = table_parts(saved)
    table = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert table.findtext(".//{*}totalsRowFormula") == formula
    for book in untouched, ruxcel.Workbook.open_read_bytes(saved):
        assert book.worksheet("Report").cell("C4").formula.expression == f"={formula}"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_renders_table_body_and_neighbors(opened: bool) -> None:
    # Arrange
    source = _workbook_with_table_totals(False)
    sheet = source.worksheet("Report")
    sheet.write("A2", text="For {{root.name}}")
    sheet.write("C3", text="{{root.amount}}")
    sheet.write("D4", text="{{root.name}}")
    template = _report_template(source, opened)

    # Act
    rendered = template.render({"name": "Ada", "amount": 12})
    rendered.commit()
    saved = rendered.to_bytes()

    # Assert
    for book in rendered, ruxcel.Workbook.open_read_bytes(saved):
        report = book.worksheet("Report")
        assert report.cell("A2").value == "For Ada"
        assert report.cell("B2").value == "Name"
        assert report.cell("C2").value == "Sum"
        assert report.cell("C3").number == 12
        assert report.cell("C4").formula.expression == "=SUBTOTAL(109,[Sum])"
        assert report.cell("D4").value == "Ada"
        assert report.table("Items").spec.headers == ["Name", "Sum"]
        assert report.table("Items").spec.totals == {"Sum": "sum"}
    parts = table_parts(saved)
    table = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert table.find(".//{*}tableColumn[@name='Sum'][@totalsRowFunction='sum']") is not None
    xml = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert xml.findtext(".//{*}c[@r='C3']/{*}v") == "12"
    assert xml.findtext(".//{*}c[@r='C4']/{*}f") == "SUBTOTAL(109,[Sum])"
    assert _xml_report_text(saved)["C2"] == "Sum"
    assert sheet.cell("C3").value == "{{root.amount}}"


def test_template_renders_first_body_row_without_table_header() -> None:
    # Arrange
    source = open_table_without_header_row()
    source.worksheet("Report").write("A2", text="{{root.amount}}")
    template = ruxcel.Template.compile(source)

    # Act
    rendered = template.render({"amount": 10})
    saved = rendered.to_bytes()

    # Assert
    assert_no_header_or_filter(table_parts(saved))
    for book in rendered, ruxcel.Workbook.open_read_bytes(saved):
        assert book.worksheet("Report").cell("A2").number == 10


@pytest.mark.parametrize("origin", ["open_template", "compile_edit", "compile_new"])
@pytest.mark.parametrize(("count", "expected"), [(0, "A2:A4"), (1, "A3:A5"), (4, "A6:A8")])
def test_template_moves_table_with_repeating_rows(origin: str, count: int, expected: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{item.a}}", "{{/items}}"])
    spec = ruxcel.TableSpec(
        name="Items", headers=["V"], style="TableStyleDark3", column_formats={"V": "0.00"}
    )
    sheet.write_matrix("A5", [[11], [22]], table=spec)
    if origin == "compile_edit":
        source = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    template = _report_template(source, origin == "open_template")
    first, last = expected.split(":")

    # Act
    rendered = template.render({"items": [{"a": 8}] * count})
    pending = rendered.worksheet("Report").table("Items").spec.range
    rendered.commit()
    saved = rendered.to_bytes()
    repeated = rendered.to_bytes()

    # Assert
    assert pending == expected
    parts = table_parts(saved)
    assert table_parts(repeated) == parts
    definition = ElementTree.fromstring(parts["xl/tables/table1.xml"])
    assert definition.get("ref") == expected
    assert definition.find(f"{{*}}autoFilter[@ref='{expected}']") is not None
    worksheet = ElementTree.fromstring(parts["xl/worksheets/sheet1.xml"])
    assert worksheet.findtext(f".//{{*}}c[@r='{last}']/{{*}}v") == "22"
    for book in rendered, ruxcel.Workbook.open_read_bytes(saved):
        current = book.worksheet("Report")
        table = current.table("Items")
        assert table.spec.range == expected
        assert table.spec.style == "TableStyleDark3"
        assert table.spec.column_formats == {"V": "0.00"}
        assert table.top_left.value == current.cell(first).value == "V"
        assert current.cell(last).number == 22
    assert source.worksheet("Report").table("Items").spec.range == "A5:A7"


def _write_repeating_rows(data: ruxcel.Worksheet) -> None:
    data.write("A3", text="{{#items}}")
    data.write("A4", text="{{ item.name }}")
    data.write("A5", text="{{/items}}")


def _workbook_with_repeating_rows(sheet: str) -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    _write_repeating_rows(source.add_worksheet(sheet))
    source.add_worksheet("Other")
    return source


@pytest.mark.parametrize(
    ("filter_xml", "expected_filters"),
    [("", []), ("<autoFilter/>", ["B4:B5"])],
    ids=["disabled", "implicit"],
)
@pytest.mark.parametrize(
    "totals_xml",
    [
        'totalsRowShown="1" totalsRowCount="1"',
        'totalsRowCount="01"',
        'totalsRowCount=" 1 "',
        'totalsRowShown=" true " totalsRowCount="1"',
    ],
    ids=["standard", "leading-zero", "padded-count", "padded-flag"],
)
def test_template_moves_tables_across_multiple_blocks(
    filter_xml: str, expected_filters: list[str], totals_xml: str
) -> None:
    # Arrange
    source = _workbook_with_repeating_rows("Report")
    sheet = source.worksheet("Report")
    sheet.write_matrix("A1", [[1]], table=ruxcel.TableSpec(name="Fixed", headers=["V"]))
    sheet.write_matrix(
        "B6", [[2]], table=ruxcel.TableSpec(name="Items", headers=["V"], style="TableStyleDark2")
    )
    sheet.write_column("A8", ["{{#fees}}", "{{item.fee}}", "{{/fees}}"])
    sheet.write_matrix("C11", [[3], ["Total"]], table=ruxcel.TableSpec(name="Fees", headers=["V"]))
    data = replace_zip_part(
        source.to_bytes(),
        "xl/tables/table2.xml",
        lambda xml: xml.replace('<autoFilter ref="B6:B7"/>', filter_xml).replace(
            'showFirstColumn="0"', 'showFirstColumn="1"'
        ),
    )
    # The source has a totals label without a formula below the repeated rows.
    data = replace_zip_part(
        data,
        "xl/tables/table3.xml",
        lambda xml: (
            xml.replace(' totalsRowShown="0"', "")
            .replace('totalsRowCount="0"', totals_xml)
            .replace('<autoFilter ref="C11:C13"/>', '<autoFilter ref="C11:C12"/>')
            .replace('name="V"', 'name="V" totalsRowLabel="Total"')
        ),
    )
    template = ruxcel.Workbook.open_template_bytes(data)
    original = table_parts(data)

    # Act
    moved = template.render({"items": [{"name": "Ada"}], "fees": [{"fee": 4}] * 4})
    balanced = template.render({"items": [{"name": "Lin"}] * 4, "fees": [{"fee": 5}] * 2})
    table = balanced.worksheet("Report").table("Items")
    spec = table.spec
    spec.style = "TableStyleLight3"
    table.apply_spec(spec)
    saved = moved.to_bytes()
    second = balanced.to_bytes()

    # Assert
    parts = table_parts(saved)
    assert parts["xl/tables/table1.xml"] == original["xl/tables/table1.xml"]
    items = ElementTree.fromstring(parts["xl/tables/table2.xml"])
    assert items.get("ref") == "B4:B5"
    assert [f.get("ref") for f in items.findall("{*}autoFilter")] == expected_filters
    assert items.find("{*}tableStyleInfo[@showFirstColumn='1']") is not None
    fees = ElementTree.fromstring(parts["xl/tables/table3.xml"])
    assert fees.get("ref") == "C10:C12"
    assert fees.find("{*}autoFilter[@ref='C10:C11']") is not None
    assert fees.find(".//{*}tableColumn[@totalsRowLabel='Total']") is not None
    for book in moved, ruxcel.Workbook.open_read_bytes(saved):
        report = book.worksheet("Report")
        assert report.table("Fixed").spec.range == "A1:A2"
        assert report.table("Items").spec.range == "B4:B5"
        assert report.table("Items").spec.style == "TableStyleDark2"
        assert report.cell("B5").number == 2
        assert report.table("Fees").spec.range == "C10:C12"
        assert report.table("Fees").spec.totals == {}
        assert report.cell("C12").value == "Total"
    assert table_parts(second)["xl/tables/table3.xml"] == original["xl/tables/table3.xml"]
    edited = ruxcel.Workbook.open_read_bytes(second).worksheet("Report").table("Items")
    assert edited.spec.range == "B7:B8"
    assert edited.spec.style == "TableStyleLight3"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_template_rejects_table_inside_repeating_rows(opened: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A1", text="{{#items}}")
    sheet.write_matrix("A2", [[11]], table=ruxcel.TableSpec(name="Items", headers=["V"]))
    sheet.write("A4", text="{{/items}}")
    template = _report_template(source, opened)
    before = None if opened else table_parts(source.to_bytes())

    # Act / Assert
    for _ in range(2):
        with pytest.raises(ValueError, match=r"repeating rows cannot intersect .*table"):
            template.render({"items": []})
    if before is not None:
        assert table_parts(source.to_bytes()) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("block", "unsafe", "safe"),
    [
        ("Straße", "Straße", "Strasse"),
        ("Straße", "Straße", "STRASSE"),
        ("Strasse", "Strasse", "Straße"),
        ("Strasse", "STRASSE", "Straße"),
    ],
)
def test_template_distinguishes_case_folded_sheets(
    opened: bool,
    block: str,
    unsafe: str,
    safe: str,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Straße").write("A1", number=10)
    source.add_worksheet("Strasse").write("A1", number=20)
    _write_repeating_rows(source.worksheet(block))
    source.add_worksheet("Other").write("C1", text="{{ root.formula }}")
    if opened:
        source = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    template = ruxcel.Template.compile(source)
    items = [{"name": "Ada"}]
    allowed = f"=SUM('{safe}'!A1:A7)"

    # Act
    with pytest.raises(ValueError, match=rf"Template\.render.*{block}!3:5"):
        template.render({"items": items, "formula": ruxcel.Formula(f"=SUM('{unsafe}'!A1:A7)")})
    rendered = template.render({"items": items, "formula": ruxcel.Formula(allowed)})
    output = rendered.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    assert rendered.worksheet(block).cell("A3").value == "Ada"
    assert rendered.worksheet("Other").cell("C1").formula.expression == allowed
    assert reopened.worksheet(block).cell("A3").value == "Ada"
    assert reopened.worksheet("Other").cell("C1").formula.expression == allowed
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet3.xml"))
    assert xml.findtext(".//{*}c[@r='C1']/{*}f") == allowed[1:]


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("sheet", "formula"),
    [
        ("Data", "=SUM(Data!A1:A7)"),
        ("Data", "=SUM(Data!A1:A4)"),
        ("Data", "=SUM(Data!$A$1:B$3)"),
        ("Data", "=SUM(Data!$B7:$A5)"),
        ("Café '26", "=SUM('Café ''26'!$A$7 : 'Café ''26'!B1)"),
        ("Data", '=INDIRECT("Other!A1")+SUM(Data!A1:A7)'),
        ("Data", "=IFERROR(#N/A,Data!A4)"),
        ("Data", "=ÉclairTotal+Data!A4"),
        ("Data", "=SUM(Data!1:7)"),
        ("Data", "=SUM(Data!$4:$4)"),
        ("Data", "=SUM(Data!$A:$B)"),
        ("Data", "=SUM('Data'!$7 : 'Data'!5)"),
        ("Café", "=SUM('CAFÉ'!A1:A7)"),
        ("Data", "=SUM([1]Other!A1:A7,Data!A1:A7)"),
    ],
    ids=[
        "cover",
        "partial",
        "first",
        "last",
        "quoted-reverse",
        "indirect",
        "error",
        "unicode",
        "whole-rows",
        "whole-row",
        "whole-columns",
        "whole-rows-reverse",
        "quoted-case",
        "after-external",
    ],
)
def test_template_rejects_range_across_repeating_rows(
    opened: bool,
    sheet: str,
    formula: str,
) -> None:
    # Arrange
    source = _workbook_with_repeating_rows(sheet)
    source.worksheet("Other").write("C1", formula=formula)
    if opened:
        source = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    template = ruxcel.Template.compile(source)

    # Act / Assert
    with pytest.raises(ValueError, match=rf"Template\.render.*{sheet}!3:5.*formula"):
        template.render({"items": [{"name": "Ada"}, {"name": "Lin"}]})
    with pytest.raises(ValueError, match="formula"):
        template.render({"items": []})
    data = source.worksheet(sheet)
    assert data.cell("A3").value == "{{#items}}"
    assert data.cell("A4").value == "{{ item.name }}"
    assert data.cell("A5").value == "{{/items}}"
    assert source.worksheet("Other").cell("C1").formula.expression == formula


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("render_formulas", [False, True], ids=["typed", "formula-placeholder"])
def test_template_checks_references_after_substitution(opened: bool, render_formulas: bool) -> None:
    # Arrange
    source = _workbook_with_repeating_rows("Data")
    other = source.worksheet("Other")
    safe: str | ruxcel.Formula
    if render_formulas:
        other.write("C1", formula="=SUM({{ root.formula }})")
        unsafe = ruxcel.Formula("Data!A1:A7")
        safe = "Data!A1:A7"
    else:
        other.write("C1", text="{{ root.formula }}")
        unsafe = ruxcel.Formula("=SUM(Data!A1:A7)")
        safe = ruxcel.Formula('=SUM("Data!A1:A7")')
    if opened:
        source = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    template = ruxcel.Template.compile(source, render_formulas=render_formulas)
    items = [{"name": "Ada"}, {"name": "Lin"}]

    # Act
    with pytest.raises(ValueError, match=r"Template\.render.*Data!3:5.*formula"):
        template.render({"items": items, "formula": unsafe})
    rendered = template.render({"items": items, "formula": safe})
    output = rendered.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    assert rendered.worksheet("Other").cell("C1").formula.expression == '=SUM("Data!A1:A7")'
    assert reopened.worksheet("Other").cell("C1").formula.expression == '=SUM("Data!A1:A7")'
    assert reopened.worksheet("Data").cell("A4").value == "Lin"
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
    assert xml.findtext(".//{*}c[@r='C1']/{*}f") == 'SUM("Data!A1:A7")'


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    "formula",
    [
        "=SUM(Other!A1:A4)",
        "=SUM(A1:A2,Data!$A6:A$7)",
        '="Literal ""Data!A1:A7"" A4"&INDIRECT("Data!A4")',
        "=SUM(Items[[#Data],[Q4]],Items[Volume])",
        "=SUM(Data!$1:2,6:$7)",
        "=SUM(Other!$4:4,Other!A:$B)",
        "=SUM([1]Data!A1:A7)",
        "=SUM('[Another.xlsx]Other'!A1:A7)",
        "=SUM('[Another.xlsx]Data'!$A:$B,[1]Data!1:7)",
    ],
    ids=[
        "other-sheet",
        "disjoint",
        "literal",
        "table-headers",
        "adjacent",
        "other-axes",
        "external",
        "external-quoted",
        "external-axes",
    ],
)
def test_template_preserves_formula_outside_repeating_rows(opened: bool, formula: str) -> None:
    # Arrange
    source = _workbook_with_repeating_rows("Data")
    source.worksheet("Other").write_matrix(
        "A1",
        [["Q4", "Volume"], [10, 20]],
        table=ruxcel.TableSpec(header_first_row=True, name="Items"),
    )
    source.worksheet("Data").write("C1", formula=formula)
    if opened:
        source = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    template = ruxcel.Template.compile(source)

    # Act
    first = template.render({"items": [{"name": "Ada"}, {"name": "Lin"}]})
    second = template.render({"items": [{"name": "Bob"}]})

    # Assert
    for rendered, names in ((first, ["Ada", "Lin"]), (second, ["Bob", ""])):
        result = rendered.worksheet("Data")
        assert [result.cell(address).value for address in ("A3", "A4")] == names
        assert result.cell("C1").formula.expression == formula
        output = rendered.to_bytes()
        reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Data")
        assert [reopened.cell(address).value for address in ("A3", "A4")] == names
        assert reopened.cell("C1").formula.expression == formula
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.findtext(".//{*}c[@r='C1']/{*}f") == formula[1:]


def _template_with_formula_groups() -> bytes:
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("S")
    sheet.write("A1", formula=ruxcel.Formula("=C1:C2", 3))
    sheet.write("A2", number=1)
    sheet.write("B1", text="{{ root.title }}")
    sheet.write_column("B3", ["{{#items}}", "{{item.a}}", "{{/items}}"])
    sheet.write_column("C1", [3, 1])
    sheet.write("D1", formula=ruxcel.Formula("=C1+1", 4))
    sheet.write("D2", formula=ruxcel.Formula("=C2+1", 2))
    sheet.write("E1", formula=ruxcel.Formula("=SEQUENCE(2)", 1))
    sheet.write("E2", number=2)
    sheet.write("F1", link="https://example.com")

    return replace_sheet_xml(
        source.to_bytes(),
        lambda xml: (
            xml.replace("<f>C1:C2", '<f t="array" ref="A1:A2" ca="1">C1:C2')
            .replace("<f>C1+1", '<f t="shared" ref="D1:D2" si="7">C1+1')
            .replace("<f>C2+1</f>", '<f t="shared" si="7"/>')
            .replace('ref="E1"', 'ref="E1:E2"')
        ),
    )


def test_opened_workbooks_keep_lazy_formulas_after_path_replacement(tmp_path: Path) -> None:
    # Arrange
    path = tmp_path / "source.xlsx"
    path.write_bytes(_template_with_formula_groups())
    read = ruxcel.Workbook.open_read(path).worksheet("S")
    edit = ruxcel.Workbook.open_edit(path)
    template = ruxcel.Workbook.open_template(path)
    replacement = tmp_path / "replacement.xlsx"
    replacement.write_bytes(b"not an XLSX")

    # Act
    replacement.replace(path)
    first = read.cell("D2").formula
    edit.worksheet("S").write("B2", text="edited")
    left = template.render({"title": "Left", "items": [{"a": "one"}]})
    right = template.render({"title": "Right", "items": [{"a": "two"}]})
    left.worksheet("S").write("B2", text="left only")

    # Assert
    assert first.expression == "=C2+1"
    assert first.cached_value == 2
    assert read.cell("A1").formula.cached_value == 3
    assert read.cell("C1").number == 3
    assert read.cell("F1").link.url == "https://example.com"
    with pytest.raises(TypeError, match="read-only workbook"):
        read.write("C1", number=4)
    with pytest.raises(ValueError, match="array formula"):
        edit.worksheet("S").write("A2", number=9)
    for book, title, note in (
        (edit, "{{ root.title }}", "edited"),
        (left, "Left", "left only"),
        (right, "Right", ""),
    ):
        output = book.to_bytes()
        xml = ElementTree.fromstring(_checked_sheet_xml(output))
        assert xml.find(".//{*}c[@r='D2']/{*}f[@t='shared'][@si='7']") is not None
        sheet = ruxcel.Workbook.open_read_bytes(output).worksheet("S")
        assert sheet.cell("B1").value == title
        assert sheet.cell("B2").value == note
        assert sheet.cell("D2").formula.expression == "=C2+1"
    assert path.read_bytes() == b"not an XLSX"


def _open_grouped_template(
    data: bytes, origin: str
) -> tuple[ruxcel.Template, ruxcel.Workbook | None]:
    if origin == "bytes":
        return ruxcel.Workbook.open_template_bytes(data), None
    source = ruxcel.Workbook.open_edit_bytes(data)
    if origin == "read":
        _ = source.worksheet("S").cell("A1").formula
    if origin == "edited":
        source.worksheet("S").write("B2", text="edited")
    return ruxcel.Template.compile(source), source


@pytest.mark.parametrize("origin", ["bytes", "compiled", "read", "edited"])
def test_template_preserves_formula_groups_above_repeating_rows(origin: str) -> None:
    # Arrange
    template, _ = _open_grouped_template(_template_with_formula_groups(), origin)

    # Act
    rendered = template.render({"title": "Report", "items": [{"a": "Ada"}]})
    first = rendered.to_bytes()
    rendered.commit()
    second = rendered.to_bytes()

    # Assert
    for saved in (first, second):
        xml = ElementTree.fromstring(_checked_sheet_xml(saved))
        assert_formula_xml(xml, "A1", "C1:C2", "n", "3")
        assert_formula_xml(xml, "D1", "C1+1", "n", "4")
        assert_formula_xml(xml, "D2", "", "n", "2")
        assert_formula_xml(xml, "E1", "_xlfn.SEQUENCE(2)", "n", "1")
        assert xml.find(".//{*}c[@r='A1']/{*}f[@t='array'][@ref='A1:A2'][@ca='1']") is not None
        assert xml.find(".//{*}c[@r='D1']/{*}f[@t='shared'][@ref='D1:D2'][@si='7']") is not None
        assert xml.find(".//{*}c[@r='D2']/{*}f[@t='shared'][@si='7']") is not None
        assert xml.find(".//{*}c[@r='E1'][@cm='1']/{*}f[@t='array'][@ref='E1:E2']") is not None
        sheet = ruxcel.Workbook.open_edit_bytes(saved).worksheet("S")
        assert sheet.cell("B1").value == "Report"
        assert sheet.cell("B2").value == ("edited" if origin == "edited" else "")
        assert sheet.cell("B3").value == "Ada"
        assert sheet.cell("A1").formula.cached_value == 3
        assert sheet.cell("A2").number == 1
        assert sheet.cell("D2").formula.expression == "=C2+1"
        assert sheet.cell("D2").formula.cached_value == 2
        assert sheet.cell("E1").formula.cached_value == 1
        assert sheet.cell("E2").number == 2
        assert sheet.cell("F1").link.url == "https://example.com"
        with pytest.raises(ValueError, match="array formula"):
            sheet.write("A2", number=9)
        with pytest.raises(ValueError, match="spill formula"):
            sheet.write("E2", number=9)


@pytest.mark.parametrize("origin", ["bytes", "compiled", "read"])
@pytest.mark.parametrize("column", ["A", "D", "E"], ids=["array", "shared", "spill"])
def test_template_rejects_empty_formula_group_member_at_marker(origin: str, column: str) -> None:
    # Arrange
    data = replace_sheet_xml(
        _template_with_formula_groups(),
        lambda xml: xml.replace(f'ref="{column}1:{column}2"', f'ref="{column}1:{column}3"'),
    )
    template, source = _open_grouped_template(data, origin)

    # Act / Assert
    for items in ([{"a": "Ada"}], []):
        with pytest.raises(ValueError, match=r"Template\.render.*S!3:5.*formula"):
            template.render({"title": "Report", "items": items})

    # Assert
    if source is not None:
        assert source.worksheet("S").cell("B1").value == "{{ root.title }}"
        assert source.worksheet("S").cell("B3").value == "{{#items}}"
        assert _checked_sheet_xml(source.to_bytes()) == _checked_sheet_xml(data)


@pytest.mark.parametrize("address", ["B4", "B6"], ids=["inside", "below"])
def test_template_rejects_formula_in_or_below_repeating_rows(address: str) -> None:
    # Arrange
    source = _workbook_with_repeating_rows("Data")
    source.worksheet("Data").write(address, formula="=1+2")
    template = ruxcel.Workbook.open_template_bytes(source.to_bytes())

    # Act / Assert
    with pytest.raises(ValueError, match=r"Template\.render.*Data!3:5.*formula"):
        template.render({"items": [{"name": "Ada"}]})


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("commit", [False, True], ids=["pending", "committed"])
def test_template_repeats_direct_font_with_range_patch(opened: bool, commit: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    if opened:
        source = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
        sheet = source.worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    font = ruxcel.Font(italic=True, name="Arial", size=13)
    sheet.cell("A2").set_style(ruxcel.Style(number_format="0.00", font=font))
    sheet.range("A2:A2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    if commit:
        source.commit()

    # Act
    template = ruxcel.Template.compile(source)
    rendered = template.render({"items": [{"name": "Ada"}, {"name": "Lin"}]})
    data = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data)

    # Assert
    for address, name in (("A1", "Ada"), ("A2", "Lin")):
        styles, xf = _xml_direct_style(data, address)
        xml_font = styles.findall("{*}fonts/{*}font")[int(xf.attrib["fontId"])]
        assert xml_font.find("{*}name[@val='Arial']") is not None
        assert xml_font.find("{*}sz[@val='13']") is not None
        assert xml_font.find("{*}b") is not None
        assert xml_font.find("{*}i") is not None
        for result in rendered, restored:
            current = result.worksheet("Report").cell(address)
            assert current.value == name
            assert current.style.number_format == "0.00"
            direct = current.style.font
            assert direct is not None
            assert direct.name == "Arial"
            assert direct.size == 13
            assert direct.bold is True
            assert direct.italic is True


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("commit", [False, True], ids=["pending", "committed"])
def test_template_repeats_patched_styles_without_inheriting_markers(
    opened: bool, commit: bool
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("A2", text="old", style=ruxcel.Style(number_format="0.00"))
    sheet.write("B1", blank=True, style=ruxcel.Style(number_format="0.0000"))
    sheet.write("B2", text="Name")
    sheet.write("C2", blank=True, style=ruxcel.Style(number_format="0.000"))
    if opened:
        source = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
        sheet = source.worksheet("Report")

    sheet.write_matrix("A1", [["{{#items}}"], ["{{ item.name }}"], ["{{/items}}"]])
    sheet.range("A2:B2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    if commit:
        source.commit()

    # Act
    template = ruxcel.Template.compile(source)
    rendered = template.render({"items": [{"name": "Ada"}, {"name": "Lin"}]})
    output = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    for book in rendered, restored:
        report = book.worksheet("Report")
        for row, name in ((1, "Ada"), (2, "Lin")):
            assert report.cell(f"A{row}").value == name
            for column, code in (("A", "0.00"), ("B", "General")):
                style = report.cell(f"{column}{row}").style
                assert style.number_format == code
                assert style.font is not None
                assert style.font.bold is True
            assert report.cell(f"C{row}").style.number_format == "0.000"
    assert_package_relationships(output)
    cells = _xml_values_formats_and_bold(output)
    for row in (1, 2):
        assert cells[f"A{row}"][1:] == ("0.00", True)
        assert cells[f"B{row}"][1:] in ((None, True), ("General", True))
        assert cells[f"C{row}"] == (None, "0.000", False)


@pytest.mark.parametrize(
    ("count", "insert_at", "moved", "recompile"),
    [
        (1, 9, "B6", False),
        (4, 9, "B10", False),
        (1, 1, "B7", False),
        (4, 1, "B10", False),
        (1, 1, "B7", True),
    ],
)
def test_template_moves_source_style_only_with_its_value(
    count: int, insert_at: int, moved: str, recompile: bool
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    sheet.write("B8", number=4, style=ruxcel.Style(number_format="0.000"))
    template = ruxcel.Workbook.open_template_bytes(source.to_bytes())

    # Act
    rendered = template.render({"items": [{"name": "Ada"}] * count})
    if recompile:
        rendered = ruxcel.Template.compile(rendered).render({})
    report = rendered.worksheet("Report")
    report.insert_rows(insert_at)
    output = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    for result in report, restored:
        assert _number_and_format(result.cell(moved)) == (4, "0.000")
        for address in ("B8", "B9"):
            assert result.cell(address).type is ruxcel.CellType.EMPTY
            assert result.cell(address).style.number_format == "General"
    assert_package_relationships(output)
    cells = _xml_values_formats_and_bold(output)
    assert {key: cell for key, cell in cells.items() if key.startswith("B")} == {
        moved: ("4", "0.000", False)
    }


def _rows_with_heights(data: bytes, expected: dict[int, int]) -> dict[int, ElementTree.Element]:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    rows = xml.findall("{*}sheetData/{*}row")
    numbers = [int(row.attrib["r"]) for row in rows]
    assert numbers == sorted(set(numbers))
    assert all(1 <= row <= 1_048_576 for row in numbers)
    assert {
        int(row.attrib["r"]): (float(row.attrib["ht"]), row.get("customHeight"))
        for row in rows
        if "ht" in row.attrib or "customHeight" in row.attrib
    } == {row: (height, "1") for row, height in expected.items()}
    return dict(zip(numbers, rows, strict=True))


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("count", "heights", "neighbor"),
    [(0, {5: 27}, 4), (1, {1: 21, 6: 27}, 5), (4, {1: 21, 2: 21, 3: 21, 4: 21, 9: 27}, 8)],
    ids=["empty", "shrink", "expand"],
)
def test_template_moves_row_heights(
    opened: bool, count: int, heights: dict[int, int], neighbor: int
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.set_row_height(2, 21)
    sheet.set_row_height(8, 27)
    sheet.write("B7", number=4, style=ruxcel.Style(number_format="0.000"))
    source.add_worksheet("Other").set_row_height(8, 33)
    if opened:
        data = replace_sheet_xml(
            source.to_bytes(),
            lambda xml: _prefixed_sheet(
                xml.replace('<row r="7"', '<row r="6" hidden="1"/><row r="7"').replace(
                    '<row r="8"', '<row outlineLevel="1" r="8"'
                )
            ),
        )
        source = ruxcel.Workbook.open_edit_bytes(data)
        sheet = source.worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])

    # Act
    rendered = ruxcel.Template.compile(source).render({"items": [{"name": "Ada"}] * count})
    report = rendered.worksheet("Report")
    before = [report.row_height(row) for row in range(1, 11)]
    saved = rendered.to_bytes()
    report.insert_rows(1)
    inserted = rendered.to_bytes()
    rendered.commit()
    repeated = rendered.to_bytes()

    # Assert
    shifted = {row + 1: height for row, height in heights.items()}
    assert before == [heights.get(row) for row in range(1, 11)]
    assert [report.row_height(row) for row in range(1, 11)] == [
        shifted.get(row) for row in range(1, 11)
    ]
    for data, expected, moved in (
        (saved, heights, neighbor),
        (inserted, shifted, neighbor + 1),
        (repeated, shifted, neighbor + 1),
    ):
        rows = _rows_with_heights(data, expected)
        restored = ruxcel.Workbook.open_read_bytes(data)
        result = restored.worksheet("Report")
        assert [result.row_height(row) for row in range(1, 11)] == [
            expected.get(row) for row in range(1, 11)
        ]
        assert _number_and_format(result.cell(f"B{moved}")) == (4, "0.000")
        assert restored.worksheet("Other").row_height(8) == 33
        if opened:
            assert [i for i, row in rows.items() if row.get("hidden") == "1"] == [moved - 1]
            assert [i for i, row in rows.items() if row.get("outlineLevel") == "1"] == [moved + 1]


@pytest.mark.parametrize("template", [False, True], ids=["direct", "template"])
@pytest.mark.parametrize("populated", [False, True], ids=["empty", "styled"])
def test_explicit_default_row_height(template: bool, populated: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.set_row_height(8, 15)
    sheet.set_row_height(9, 15)
    if populated:
        sheet.write("B9", number=4, style=ruxcel.Style(number_format="0.000"))
    if template:
        sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])

    # Act
    result = (
        ruxcel.Template.compile(source).render({"items": [{"name": "Ada"}]}) if template else source
    )
    output = result.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    first = 6 if template else 8
    for book in result, restored:
        report = book.worksheet("Report")
        assert report.row_height(first - 1) is None
        assert report.row_height(first) == report.row_height(first + 1) == 15
        if populated:
            assert _number_and_format(report.cell(f"B{first + 1}")) == (4, "0.000")
    _rows_with_heights(output, {first: 15, first + 1: 15})


def test_template_preserves_height_with_whitespace_above_block() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.set_row_height(1, 23)
    sheet.write_column("A2", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    data = replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('ht="23"', 'ht=" 23 " hidden="1"')
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    rendered = ruxcel.Template.compile(edited).render({"items": [{"name": "Ada"}]})
    output = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    for book in edited, rendered, restored:
        assert book.worksheet("Report").row_height(1) == 23
    rows = _rows_with_heights(output, {1: 23})
    assert rows[1].get("hidden") == "1"


@pytest.mark.parametrize("address", ["B1", "B2", "B8"], ids=["marker", "body", "below"])
def test_template_clears_old_cells_before_moving_rows(address: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    old = ruxcel.Style(number_format="0.00")
    sheet.write(address, number=7, style=old)
    sheet.write("C2", number=8, style=old)
    sheet.write("C4", number=9, style=ruxcel.Style(number_format="0.000"))
    source.add_worksheet("Other").write(address, number=10, style=old)
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")
    report.cell(address).clear()
    report.cell("C2").clear()
    edited.worksheet("Other").cell(address).clear()
    report.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])

    # Act
    rendered = ruxcel.Template.compile(edited).render({"items": [{"name": "Ada"}]})
    output = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    for book in rendered, restored:
        for name in ("Report", "Other"):
            cell = book.worksheet(name).cell(address)
            assert cell.type is ruxcel.CellType.EMPTY
            assert cell.style.number_format == "General"
        assert _number_and_format(book.worksheet("Report").cell("C2")) == (9, "0.000")
    assert_package_relationships(output)
    cells = _xml_values_formats_and_bold(output)
    assert set(cells) == {"A1", "C2"}
    assert cells["C2"] == ("9", "0.000", False)
    assert _xml_values_formats_and_bold(output, sheet=2) == {}


@pytest.mark.parametrize("commit", [False, True], ids=["pending", "committed"])
def test_template_repeats_style_applied_after_clear(commit: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write("B2", number=7, style=ruxcel.Style(number_format="0.00"))
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")
    report.cell("B2").clear()
    report.range("B2:B2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    report.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    if commit:
        edited.commit()

    # Act
    template = ruxcel.Template.compile(edited)
    rendered = template.render({"items": [{"name": "Ada"}, {"name": "Lin"}]})
    output = rendered.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output)

    # Assert
    for book in rendered, restored:
        for address in ("B1", "B2"):
            cell = book.worksheet("Report").cell(address)
            assert cell.type is ruxcel.CellType.EMPTY
            assert cell.style.number_format == "General"
            font = cell.style.font
            assert font is not None
            assert font.bold is True
    assert_package_relationships(output)
    cells = _xml_values_formats_and_bold(output)
    assert cells["B1"] == cells["B2"] == (None, None, True)


@pytest.mark.parametrize(
    ("early_insert", "insertions", "final_row"),
    [
        (False, (1,), 1_048_575),
        (False, (1, 1), 1_048_576),
        (False, (2,), 1_048_576),
        (True, (2,), 1_048_576),
    ],
    ids=["shift", "twice", "together", "before-and-after"],
)
def test_template_moves_empty_last_row_height(
    early_insert: bool, insertions: tuple[int, ...], final_row: int
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    source.add_worksheet("Other").write("A1", number=4, style=ruxcel.Style(number_format="0.000"))
    last = 1_048_575 if early_insert else 1_048_576
    content = (
        f'<sheetData><row r="{last - 1}" s="1" customFormat="1" hidden="1" ht="23" '
        f'customHeight="1"/><row r="{last}" outlineLevel="1" ht="27" customHeight="1"/></sheetData>'
    )
    sparse = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<sheetData/>", content))
    edited = ruxcel.Workbook.open_edit_bytes(sparse)
    sheet = edited.worksheet("Report")
    if early_insert:
        sheet.insert_rows(1)
        edited.commit()
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])

    # Act
    rendered = ruxcel.Template.compile(edited).render({"items": [{"name": "Ada"}]})
    report = rendered.worksheet("Report")
    for count in insertions:
        report.insert_rows(1, count=count)
        rendered.commit()
    outputs = rendered.to_bytes(), rendered.to_bytes()

    # Assert
    for data in outputs:
        rows = _rows_with_heights(data, {final_row - 1: 23, final_row: 27})
        styled = rows[final_row - 1]
        assert (styled.get("s"), styled.get("customFormat"), styled.get("hidden")) == (
            "1",
            "1",
            "1",
        )
        assert rows[final_row].get("outlineLevel") == "1"


def _workbook_with_hidden_last_row() -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    sparse = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace(
            "<sheetData/>", '<sheetData><row r="1048576" hidden="1"/></sheetData>'
        ),
    )
    return ruxcel.Workbook.open_edit_bytes(sparse)


@pytest.mark.parametrize("prefixed", [False, True])
def test_clear_after_repeat_and_insert_preserves_unmapped_neighbor(prefixed: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    rows = (
        '<sheetData><row r="2"><c r="B2" t="d"><v>2026-12-17</v></c></row>'
        '<row r="5"><c r="B5" t="n"><v/></c></row></sheetData>'
    )
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<sheetData/>", rows))
    if prefixed:
        data = replace_sheet_xml(data, _prefixed_sheet)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Report").write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    workbook = ruxcel.Template.compile(edited).render({"items": [{"name": "X"}, {"name": "Y"}]})
    sheet = workbook.worksheet("Report")
    sheet.insert_rows(1)
    workbook.commit()

    # Act
    sheet.range("B3:C3").clear()
    sheet.cell("B5").clear()
    output = workbook.to_bytes()

    # Assert
    result = _rows_with_heights(output, {})
    assert result[3].find("{*}c[@r='B3']") is None
    assert result[2].findtext("{*}c[@r='B2']/{*}v") == "2026-12-17"
    assert set(_xml_values_formats_and_bold(output)) == {"A2", "A3", "B2"}


@pytest.mark.parametrize(
    ("cell", "value"),
    [
        ('<q:c r="B2"/>', None),
        ('<q:c r="B2" t="d"><m:v>2026-12-17</m:v></q:c>', "2026-12-17"),
    ],
)
def test_clear_after_repeat_preserves_row_namespaces(cell: str, value: str | None) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rows = (
        f'<sheetData><row r="2" xmlns:q="{main}" xmlns:m="{main}">'
        f'{cell}<c r="C2"><v>5</v></c></row></sheetData>'
    )
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<sheetData/>", rows))
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])

    # Act
    sheet.range("C2:D2").clear()
    workbook = ruxcel.Template.compile(edited).render({"items": [{"name": "X"}, {"name": "Y"}]})
    workbook.worksheet("Report").cell("B2").clear()
    output = workbook.to_bytes()

    # Assert
    result = _rows_with_heights(output, {})
    copied = result[1].find(f"{{{main}}}c[@r='B1']")
    assert copied is not None
    assert copied.findtext(f"{{{main}}}v") == value
    assert set(_xml_values_formats_and_bold(output)) == {"A1", "B1", "A2"}


def test_clear_preserves_last_row_attributes_and_bounds() -> None:
    # Arrange
    workbook = _workbook_with_hidden_last_row()
    sheet = workbook.worksheet("Report")
    sheet.write("B1048576", number=4)

    # Act
    sheet.range("A1048576:B1048576").clear()
    workbook.commit()

    # Assert
    with pytest.raises(ValueError, match="worksheet bounds"):
        sheet.insert_rows(1)
    row = _rows_with_heights(workbook.to_bytes(), {})[1_048_576]
    assert row.get("hidden") == "1"
    assert row.find("{*}c") is None


def test_template_rejects_moving_hidden_row_past_last_row() -> None:
    # Arrange
    edited = _workbook_with_hidden_last_row()
    sheet = edited.worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    template = ruxcel.Template.compile(edited)

    # Act / Assert
    with pytest.raises(ValueError, match="worksheet bounds"):
        template.render({"items": [{"name": "Ada"}] * 4})
    rendered = template.render({"items": [{"name": "Ada"}]})
    with pytest.raises(ValueError, match="worksheet bounds"):
        rendered.worksheet("Report").insert_rows(1, count=3)

    # Assert
    rows = _rows_with_heights(rendered.to_bytes(), {})
    assert rows[1_048_574].get("hidden") == "1"
    assert rows[1][0].get("r") == "A1"


def test_template_does_not_restore_hidden_row_after_clear() -> None:
    # Arrange
    edited = _workbook_with_hidden_last_row()
    sheet = edited.worksheet("Report")
    sheet.clear()
    sheet.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])

    # Act
    rendered = ruxcel.Template.compile(edited).render({"items": [{"name": "Ada"}] * 4})
    output = rendered.to_bytes()

    # Assert
    rows = _rows_with_heights(output, {})
    assert list(rows) == [1, 2, 3, 4]
    assert all("hidden" not in row.attrib for row in rows.values())


@pytest.mark.parametrize("final_row", [1_048_575, 1_048_576])
def test_template_shrinking_rows_frees_space_at_last_row(final_row: int) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.000")
    sheet.write("B1048576", number=4, style=style)
    sheet.write("C1048576", link="https://example.com", style=style)
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    report = edited.worksheet("Report")
    report.write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    template = ruxcel.Template.compile(edited)

    # Act
    rendered = template.render({"items": [{"name": "Ada"}]})
    result = rendered.worksheet("Report")
    shifted = _number_and_format(result.cell("B1048574"))
    result.insert_rows(1)
    if final_row == 1_048_576:
        rendered.commit()
        result.insert_rows(1)
    output = rendered.to_bytes()

    # Assert
    assert shifted == (4, "0.000")
    assert _number_and_format(result.cell(f"B{final_row}")) == (4, "0.000")
    assert_package_relationships(output)
    cells = _xml_values_formats_and_bold(output)
    assert cells[f"B{final_row}"] == ("4", "0.000", False)
    assert cells[f"C{final_row}"][1:] == ("0.000", False)
    assert len(cells) == 3
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    assert all(int(row.attrib["r"]) <= 1_048_576 for row in xml.findall(".//{*}row"))
    (link,) = xml.findall(".//{*}hyperlink")
    assert link.get("ref") == f"C{final_row}"
    id_attribute = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    (relationship,) = [
        item for item in relationships if item.get("Id") == link.attrib[id_attribute]
    ]
    assert relationship.attrib["Type"].endswith("/hyperlink")
    assert relationship.get("TargetMode") == "External"
    assert relationship.get("Target") == "https://example.com"


def test_opened_template_repeats_rows_in_package() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", text="{{#items}}")
    worksheet.write("A2", text="{{ item.name }}", style=ruxcel.Style(font=ruxcel.Font(bold=True)))
    worksheet.write("B2", link=ruxcel.Link("https://example.com", "Example"))
    worksheet.write("A3", text="{{/items}}")
    worksheet.write("A4", text="Total: {{ root.total }}")

    # Act
    rendered = ruxcel.Workbook.open_template_bytes(source.to_bytes()).render(
        {"items": [{"name": "Ada"}, {"name": "Lin"}], "total": 2}
    )
    result = ruxcel.Workbook.open_read_bytes(rendered.to_bytes()).worksheet("Report")

    # Assert
    assert result.cell("A1").value == "Ada"
    assert result.cell("A2").value == "Lin"
    assert _cell_font(result.cell("A1")).bold is True
    assert result.cell("B1").link.display_text == "Example"
    assert result.cell("B2").link.url == "https://example.com"
    assert result.cell("A3").value == "Total: 2"
    assert_package_relationships(rendered.to_bytes())

    # Act
    empty = ruxcel.Workbook.open_template_bytes(source.to_bytes()).render({"items": [], "total": 0})
    empty_bytes = empty.to_bytes()

    # Assert
    assert (
        ruxcel.Workbook.open_read_bytes(empty_bytes).worksheet("Report").cell("A1").value
        == "Total: 0"
    )
    assert_package_relationships(empty_bytes)


def _link_xml(data: bytes) -> dict[str, tuple[str | None, str | None]]:
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        relationships = ElementTree.fromstring(archive.read(_REPORT_RELS))
    rels = [item for item in relationships if item.get("Type") != _TABLE_REL_TYPE]
    links = root.findall("{*}hyperlinks/{*}hyperlink")
    key = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    targets = {item.attrib["Id"]: item.attrib["Target"] for item in rels}
    assert all(item.attrib["Type"].endswith("/hyperlink") for item in rels)
    assert all(item.get("TargetMode") == "External" for item in rels)
    assert set(targets) == {link.attrib[key] for link in links if key in link.attrib}
    return {
        link.attrib["ref"]: (targets.get(link.attrib.get(key, "")), link.get("location"))
        for link in links
    }


_LINK_WRITES: list[tuple[Callable[[ruxcel.Worksheet, ruxcel.Link], None], str]] = [
    (lambda sheet, link: sheet.write("B1", link=link), "write: Report!B1"),
    (lambda sheet, link: sheet.write("B1", link=link.url), "write: Report!B1"),
    (
        lambda sheet, link: sheet.write_matrix("A1", [["changed", link]]),
        "write_matrix: Report!A1",
    ),
]


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("url", "problem"),
    [
        ("https://example.com/a\x01b", "XML"),
        ("https://example.com/#p\x01", "XML"),
        ("https://example.com/\x00", "XML"),
        ("https://example.com/\ufffe", "XML"),
        ("https://example.com/#\uffff", "XML"),
        ("", "empty"),
        (" \t", "empty"),
    ],
)
@pytest.mark.parametrize(
    ("write", "context"),
    _LINK_WRITES,
    ids=["link", "string", "matrix"],
)
def test_invalid_external_link_preserves_cells(
    opened: bool,
    url: str,
    problem: str,
    write: Callable[[ruxcel.Worksheet, ruxcel.Link], None],
    context: str,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    neighbor = "https://example.com/doc?id=1&x=%20"
    workbook.add_worksheet("Report").write_row("A1", [ruxcel.Link(neighbor, "keep"), "original"])
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    invalid = ruxcel.Link(url, "jump")

    # Act / Assert
    with pytest.raises(ValueError, match=f"{context}.*link.*{problem}"):
        write(report, invalid)

    # Assert
    data, snapshots = _report_round_trip(workbook, "A1", "B1")
    for snapshot in snapshots:
        assert snapshot["A1"].value == neighbor
        assert snapshot["B1"].value == "original"
    assert _link_xml(data) == {"A1": (neighbor, None)}
    with ZipFile(BytesIO(data)) as archive:
        for name in archive.namelist():
            if name.endswith(".xml"):
                ElementTree.fromstring(archive.read(name))


@pytest.mark.parametrize("url", ["file://", "file:///", "file://#d", "file:///#d", "file:///#%2F"])
def test_new_workbook_rejects_empty_file_link_target(tmp_path: Path, url: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", link="#Report!C1")
    original = workbook.to_bytes()
    path = tmp_path / "report.xlsx"
    path.write_bytes(original)
    report.write("B1", link=ruxcel.Link(url, "Jump"))

    # Act / Assert
    with pytest.raises(OSError, match=r"^to_bytes:.*empty hyperlink target"):
        workbook.to_bytes()
    with pytest.raises(OSError, match=r"^save:.*empty hyperlink target"):
        workbook.save(path)

    # Assert
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]
    assert report.cell("B1").link.url == url
    assert report.cell("A1").link.url == "#Report!C1"


@pytest.mark.parametrize(
    ("opened", "url", "target", "location"),
    [
        (False, "file:///report.xlsx#d", "report.xlsx", "d"),
        (False, "file:///a%2Fb.xlsx#p%25", "a%2Fb.xlsx", "p%25"),
        (True, "file://#d", "file://#d", None),
    ],
)
def test_nonempty_file_link_target_beside_internal_link(
    opened: bool, url: str, target: str, location: str | None
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", link="#Report!C1")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())

    # Act
    workbook.worksheet("Report").write("B1", link=ruxcel.Link(url, "Jump"))
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert _link_xml(saved) == {"A1": (None, "#Report!C1"), "B1": (target, location)}
    assert reopened.cell("A1").link.url == "#Report!C1"
    assert reopened.cell("B1").link.display_text == "Jump"
    assert reopened.cell("B1").link.url == (url if opened else f"{target}#{location}")


@pytest.mark.parametrize("edited", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize(
    ("url", "label"),
    [
        ("https://example.com/doc?id=1&x=2#section", None),
        ("https://example.com/doc?id=1&x=2#section", "A & B"),
        ("https://example.com/doc?id=1&x=%2F#ref", "keep"),
        ("https://example.com/%C3%A9/%2f?q=%01&x=%23", None),
        ("https://example.com/100%25%20off?q=%2F", "Discount"),
        ("https://example.com/doc?id=1&x=2#p%01&z", "A\x01 & B"),
        ("https://example.com/doc#section", "A\rB"),
        ("https://example.com/doc#section", "_x0041_"),
        ("https://example.com/doc#section", "_x0😀"),
        ("https://example.com/doc#_x0041_", None),
        ("https://example.com/doc#", None),
        ("https://example.com/doc", "Report"),
        ("https://example.com/doc", None),
    ],
)
def test_link_round_trip(tmp_path: Path, edited: bool, url: str, label: str | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if edited:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    path = tmp_path / "report.xlsx"
    config = ruxcel.BatchConfig(end_column="A", metadata=True)

    # Act
    report.write("A1", link=ruxcel.Link(url, label))
    before_commit = report.cell("A1")
    workbook.commit()
    after_commit = report.cell("A1")
    data = workbook.to_bytes()
    path.write_bytes(data)
    opened = (
        ruxcel.Workbook.open_read(path),
        ruxcel.Workbook.open_read_bytes(data),
        ruxcel.Workbook.open_edit(path),
        ruxcel.Workbook.open_edit_bytes(data),
    )
    repeated = opened[-1].to_bytes()
    linked: list[ruxcel.BatchCell] = []
    plain: list[ruxcel.BatchCell] = []
    for source in (path, data):
        with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
            linked.append(next(batches).rows[0][0])
        with ruxcel.scan_batches(
            source, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
        ) as batches:
            plain.append(next(batches).rows[0][0])

    # Assert
    cells: list[ruxcel.Cell | ruxcel.BatchCell] = [before_commit, after_commit]
    cells.extend(book.worksheet("Report").cell("A1") for book in opened)
    cells.append(ruxcel.Workbook.open_read_bytes(repeated).worksheet("Report").cell("A1"))
    cells.extend(linked)
    for cell in cells:
        assert cell.type is ruxcel.CellType.LINK
        assert cell.value == url
        assert cell.link.url == url
        assert cell.link.display_text == label
    for text in plain:
        assert text.type is ruxcel.CellType.TEXT
        assert text.value == (url if label is None else label)
    base, _, fragment = url.partition("#")
    expected = (base, fragment) if not edited and fragment else (url, None)
    for output in (data, repeated):
        assert _link_xml(output) == {"A1": expected}


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_distinct_encoded_link_targets(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    slash = "https://example.com/%2F#"
    literal = "https://example.com/%252F#"
    mixed = 'https://example.com/a b"%2F%2Z?x=1&y=100%'
    internal = "#Report!A1"

    # Act
    report.write("A1", link=slash)
    report.write("B1", link=literal)
    report.write("C1", link=ruxcel.Link(mixed, "A & B"))
    report.write("D1", link=internal)
    saved = workbook.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    assert report.cell("C1").link.url == mixed
    target = mixed if opened else "https://example.com/a%20b%22%2F%252Z?x=1&y=100%25"
    for data in saved, repeated:
        assert _link_xml(data) == {
            "A1": (slash, None),
            "B1": (literal, None),
            "C1": (target, None),
            "D1": (None, internal),
        }
        sheet = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        for address, url in (("A1", slash), ("B1", literal), ("C1", target), ("D1", internal)):
            cell = sheet.cell(address)
            assert cell.value == cell.link.url == url
            assert cell.link.display_text == ("A & B" if address == "C1" else None)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("url", "label", "encoded"),
    [
        ("#Report!A1", "jump", "jump"),
        ("#'Bob''s Q1 & Q2'!A1", None, "#'Bob''s Q1 & Q2'!A1"),
        ("#'Bob''s Q1 & Q2'!A1", "", ""),
        ("#Report!A1", " A\x01\r_x0041_ & B ", " A_x0001__x000D__x005F_x0041_ & B "),
        ("#Report!A1", "_x0😀", "_x0😀"),
    ],
    ids=["jump", "unlabeled", "empty", "controls", "unicode"],
)
def test_internal_link_round_trip(opened: bool, url: str, label: str | None, encoded: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="target")
    workbook.add_worksheet("Bob's Q1 & Q2").write("A1", text="other")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    style = ruxcel.Style(font=ruxcel.Font(bold=True), number_format="@")
    neighbor = "https://example.com/doc#section"
    report.write("C2", link=ruxcel.Link(neighbor, "Details"))

    # Act
    report.write("B2", link=ruxcel.Link(url, label), style=style)
    pending = workbook.to_bytes()
    workbook.commit()
    saved = workbook.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    external = (neighbor, None) if opened else ("https://example.com/doc", "section")
    for data in pending, saved, repeated:
        assert _link_xml(data) == {"B2": (None, url), "C2": external}
        assert _xml_report_text(data) == {"A1": "target", "B2": encoded, "C2": "Details"}
        with ZipFile(BytesIO(data)) as archive:
            root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        hyperlink = root.find(".//{*}hyperlink[@ref='B2']")
        assert hyperlink is not None
        if "display" in hyperlink.attrib:
            assert hyperlink.attrib["display"] == encoded
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        cell = restored.cell("B2")
        assert cell.style.font is not None
        assert cell.style.font.bold
        assert cell.style.number_format == "@"
        assert restored.cell("C2").link.url == neighbor
        config = ruxcel.BatchConfig(start_row=2, start_column="B", end_column="B", metadata=True)
        with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
            linked = next(batches).rows[0][0]
        for link in cell, linked:
            assert link.type is ruxcel.CellType.LINK
            assert link.value == link.link.url == url
            assert link.link.display_text == label
        config = ruxcel.BatchConfig(start_row=2, start_column="B", end_column="B")
        with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
            plain = next(batches).rows[0][0]
        assert plain.type is ruxcel.CellType.TEXT
        assert plain.value == (url if label is None else label)


def _report_without_location_hash(source: ruxcel.Workbook) -> bytes:
    return replace_sheet_xml(
        source.to_bytes(), lambda xml: xml.replace('location="#Report!A1"', 'location="Report!A1"')
    )


@pytest.mark.parametrize("opened", [False, True], ids=["compiled", "opened"])
@pytest.mark.parametrize("count", [0, 1, 2])
def test_template_repeats_internal_link_without_hash(opened: bool, count: int) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    sheet = source.add_worksheet("Report")
    sheet.write_column("A1", ["{{#items}}", "{{item.a}}", "{{/items}}"])
    sheet.write("B2", link=ruxcel.Link("#Report!A1", "Jump"))
    external = "https://example.com/doc#section"
    sheet.write("C2", link=ruxcel.Link(external, "Guide"))
    data = _report_without_location_hash(source)
    template = (
        ruxcel.Workbook.open_template_bytes(data)
        if opened
        else ruxcel.Template.compile(ruxcel.Workbook.open_edit_bytes(data))
    )

    # Act
    rendered = template.render({"items": [{"a": i} for i in range(count)]})
    saved = rendered.to_bytes()
    rendered.commit()
    committed = rendered.to_bytes()

    # Assert
    rows = range(1, count + 1)
    expected: dict[str, tuple[str | None, str | None]] = {}
    labels = {}
    for row in rows:
        expected[f"B{row}"] = (None, "Report!A1")
        expected[f"C{row}"] = (external, None)
        labels[f"B{row}"] = "Jump"
        labels[f"C{row}"] = "Guide"
    for output in saved, committed:
        assert _link_xml(output) == expected
        assert _xml_report_text(output) == labels
    for book in rendered, ruxcel.Workbook.open_read_bytes(saved):
        report = book.worksheet("Report")
        for row in rows:
            jump = report.cell(f"B{row}").link
            guide = report.cell(f"C{row}").link
            assert (jump.url, jump.display_text) == ("Report!A1", "Jump")
            assert (guide.url, guide.display_text) == (external, "Guide")
        assert report.cell(f"B{count + 1}").type is ruxcel.CellType.EMPTY
        assert report.cell(f"C{count + 1}").type is ruxcel.CellType.EMPTY


def test_table_sort_distinguishes_internal_and_external_links_with_same_url() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write_matrix(
        "A1", [["Rank", "Link"], [2, ruxcel.Link("#Report!A1", "Jump")], [1, "other"]]
    )
    workbook = ruxcel.Workbook.open_edit_bytes(_report_without_location_hash(source))
    sheet = workbook.worksheet("Report")
    sheet.write("B3", link=ruxcel.Link("Report!A1", "File"))
    workbook.commit()
    spec = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey("Rank")])

    # Act
    sheet.add_table("A1:B3", spec)
    saved = workbook.to_bytes()

    # Assert
    assert _link_xml(saved) == {"B2": ("Report!A1", None), "B3": (None, "Report!A1")}
    for report in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert report.cell("B2").link.url == report.cell("B3").link.url == "Report!A1"
        assert report.cell("B2").link.display_text == "File"
        assert report.cell("B3").link.display_text == "Jump"


@pytest.mark.parametrize("reopen", [False, True], ids=["new", "reopened"])
def test_replace_internal_link_with_text(reopen: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    workbook.add_worksheet("Bob's\tQ1\r\n").write("A1", text="target")
    url = "#'Bob''s\tQ1\r\n'!A1"
    report.write("B2", link=url)
    original = workbook.to_bytes()
    if reopen:
        workbook = ruxcel.Workbook.open_edit_bytes(original)
        report = workbook.worksheet("Report")

    # Act
    report.write("B2", text="done")
    saved = workbook.to_bytes()

    # Assert
    for data, locations in ((original, [url]), (saved, [])):
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            assert "xl/worksheets/_rels/sheet1.xml.rels" not in archive.namelist()
            root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert [link.get("location") for link in root.findall(".//{*}hyperlink")] == locations
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report").cell("B2")
    assert restored.type is ruxcel.CellType.TEXT
    assert restored.value == "done"


@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_link_distinguishes_empty_and_missing_labels(opened: bool, metadata: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="old")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    url = "https://example.com/doc#section"
    labels = {"A1": "", "B1": "Details", "C1": None}
    config = ruxcel.BatchConfig(end_column="C", metadata=metadata)

    # Act
    for address, label in labels.items():
        report.write(address, link=ruxcel.Link(url, label))
    data = workbook.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(data).to_bytes()

    # Assert
    for output in data, repeated:
        target = (url, None) if opened else ("https://example.com/doc", "section")
        assert _link_xml(output) == dict.fromkeys(labels, target)
        assert _xml_report_text(output) == {"A1": "", "B1": "Details", "C1": url}
        restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        default_font = restored.cell("C1").style.font
        assert default_font is not None
        with ruxcel.scan_batches(output, sheet="Report", config=config) as batches:
            row = next(batches).rows[0]
        for (address, label), streamed in zip(labels.items(), row, strict=True):
            cell = restored.cell(address)
            assert cell.type is ruxcel.CellType.LINK
            assert cell.value == url
            assert cell.link.display_text == label
            font = cell.style.font
            assert font is not None
            assert font.underline == default_font.underline
            if metadata:
                assert streamed.type is ruxcel.CellType.LINK
                assert streamed.value == url
                assert streamed.link.display_text == label
            else:
                assert streamed.type is ruxcel.CellType.TEXT
                assert streamed.value == (url if label is None else label)


@pytest.mark.parametrize("metadata", [False, True])
def test_link_with_prefixed_shared_strings(metadata: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    url = "https://example.com/doc#abc"
    workbook.add_worksheet("Report").write("A1", link=ruxcel.Link(url, " A & B "))
    data = replace_sheet_xml(workbook.to_bytes(), _prefixed_sheet)
    data = replace_zip_part(data, "xl/worksheets/_rels/sheet1.xml.rels", _prefixed_sheet)
    data = replace_zip_part(data, "xl/sharedStrings.xml", _prefixed_sheet)
    config = ruxcel.BatchConfig(end_column="A", metadata=metadata)

    # Act
    read = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1")
    edit = ruxcel.Workbook.open_edit_bytes(data).worksheet("Report").cell("A1")
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = next(batches).rows[0][0]

    # Assert
    for cell in (read, edit, streamed) if metadata else (read, edit):
        assert cell.type is ruxcel.CellType.LINK
        assert cell.value == cell.link.url == url
        assert cell.link.display_text == " A & B "
    if not metadata:
        assert streamed.type is ruxcel.CellType.TEXT
        assert streamed.value == " A & B "


@pytest.mark.parametrize(
    ("item", "expected"),
    [
        ("<si/>", ""),
        ("<si></si>", ""),
        ("<si><t/></si>", ""),
        ("<si><t></t></si>", ""),
        ("<si><t><![CDATA[A & B]]></t></si>", "A & B"),
        ("<si><t>&#x41; &#38; B</t></si>", "A & B"),
    ],
)
def test_shared_string_preserves_next_link_index(item: str, expected: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="before")
    report.write("B1", link=ruxcel.Link("https://example.com/doc#section", "label"))
    data = replace_zip_part(
        workbook.to_bytes(),
        "xl/sharedStrings.xml",
        lambda xml: xml.replace("<si><t>before</t></si>", item),
    )

    # Act
    sheet = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert sheet.cell("A1").type is ruxcel.CellType.TEXT
    assert sheet.cell("A1").value == expected
    assert sheet.cell("B1").link.display_text == "label"


def _rich_shared_strings(prefixed: bool) -> bytes:
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="blank")
    report.write("B1", text="empty")
    report.write("C1", text="paired")
    report.write("D1", text="empty text")
    report.write("F1", text="content")
    report.write("G1", link=ruxcel.Link("https://example.com/doc#abc", "label"))
    report.write("H1", text="last")

    def rich_text(xml: str) -> str:
        xml = (
            xml.replace("<si><t>blank</t></si>", "<si/>")
            .replace("<t>empty</t>", "<t/>")
            .replace("<si><t>paired</t></si>", "<si></si>")
            .replace("<t>empty text</t>", "<t></t>")
            .replace(
                "<t>label</t>",
                '\n  <r><rPr><b/></rPr><t xml:space="preserve"> First </t></r>\n'
                "  <r><t>second</t></r>\n"
                '  <rPh sb="0" eb="1"><t>phonetic</t></rPh>'
                '  <other:t xmlns:other="urn:other">extension</other:t>\n',
            )
            .replace(
                "<si><t>last</t></si>",
                '<other:si xmlns:other="urn:other"><t>ignored</t></other:si><si><t>last</t></si>',
            )
        )
        if prefixed:
            xml = _prefixed_sheet(xml)
        return xml.replace("second", "<![CDATA[& Second]]>").replace(
            "content", "&#x41;<![CDATA[ & <B>]]>&#32;"
        )

    data = replace_zip_part(workbook.to_bytes(), "xl/sharedStrings.xml", rich_text)
    if prefixed:
        data = replace_sheet_xml(data, _prefixed_sheet)
    return data


@pytest.mark.parametrize("prefixed", [False, True])
def test_read_rich_link_label_and_empty_shared_strings(tmp_path: Path, prefixed: bool) -> None:
    # Arrange
    data = _rich_shared_strings(prefixed)
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)
    config = ruxcel.BatchConfig(end_column="H", metadata=True)
    plain_config = ruxcel.BatchConfig(end_column="H")

    # Act
    opened = (
        ruxcel.Workbook.open_read(path),
        ruxcel.Workbook.open_read_bytes(data),
        ruxcel.Workbook.open_edit(path),
        ruxcel.Workbook.open_edit_bytes(data),
    )
    linked: list[tuple[ruxcel.BatchCell, ...]] = []
    plain: list[tuple[ruxcel.BatchCell, ...]] = []
    for source in (path, data):
        with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
            linked.append(next(batches).rows[0])
        with ruxcel.scan_batches(source, sheet="Report", config=plain_config) as batches:
            plain.append(next(batches).rows[0])

    # Assert
    sheets = [book.worksheet("Report") for book in opened]
    rows: list[tuple[ruxcel.Cell | ruxcel.BatchCell, ...]] = [
        tuple(sheet.cell(f"{col}1") for col in "ABCDEFGH") for sheet in sheets
    ]
    rows.extend(linked)
    for row in (*rows, *plain):
        for cell in row[:4]:
            assert cell.type is ruxcel.CellType.TEXT
            assert cell.value == ""
        assert row[4].type is ruxcel.CellType.EMPTY
        assert row[5].value == "A & <B> "
        assert row[7].value == "last"
    for row in rows:
        assert row[6].type is ruxcel.CellType.LINK
        assert row[6].value == row[6].link.url == "https://example.com/doc#abc"
        assert row[6].link.display_text == " First & Second"
    for row in plain:
        assert row[6].type is ruxcel.CellType.TEXT
        assert row[6].value == " First & Second"


def test_edit_preserves_source_shared_strings() -> None:
    # Arrange
    data = _rich_shared_strings(prefixed=True)
    with ZipFile(BytesIO(data)) as archive:
        original = archive.read("xl/sharedStrings.xml")
    edit = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    unchanged = edit.to_bytes()
    edit.worksheet("Report").write("I1", number=42)
    saved = edit.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for output in (unchanged, saved, repeated):
        assert _link_xml(output) == {"G1": ("https://example.com/doc", "abc")}
        with ZipFile(BytesIO(output)) as archive:
            strings = archive.read("xl/sharedStrings.xml")
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert strings == original
        assert sheet.findtext(".//{*}c[@r='G1']/{*}v") == "5"
        reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
        assert reopened.cell("F1").value == "A & <B> "
        assert reopened.cell("G1").link.display_text == " First & Second"
    assert ruxcel.Workbook.open_read_bytes(repeated).worksheet("Report").cell("I1").number == 42


@pytest.mark.parametrize(
    "cell",
    [
        '<c r="C2" t="s"/>',
        '<c r="C2" t="s"></c>',
        '<c r="C2" t="s"><v/></c>',
        '<c r="C2" t="s"><v>2</v></c>',
        '<c r="C2" t="s"><v>0<![CDATA[2]]></v></c>',
        '<c r="C2" t="s"><v>-1</v></c>',
        '<c r="C2" t="s"><f>A1</f><v>9</v></c>',
        '<c r="C2" t="s"><is><t>0</t></is></c>',
        '<c r="C2" t="s"><extLst><ext uri="abc"><v>0</v></ext></extLst></c>',
        '<c r="C2" t="s"><x:v xmlns:x="urn:other">0</x:v></c>',
        '<c r="C2" t="s"><v/><v>1</v></c>',
        '<c r="C2" t="s"><v><x/>1</v></c>',
        '<c r="C2" t="s"><v>1</v><v>0</v></c>',
    ],
    ids=[
        "self-closing",
        "missing",
        "empty",
        "out-of-range",
        "out-of-range-cdata",
        "negative",
        "formula",
        "inline",
        "nested",
        "foreign",
        "empty-first",
        "nested-in-value",
        "two-values",
    ],
)
@pytest.mark.parametrize("metadata", [False, True])
def test_invalid_shared_string_index_rejects_open_and_scan(
    tmp_path: Path, cell: str, metadata: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("C2", text="first")
    report.write("D2", text="second")
    data = replace_sheet_xml(
        workbook.to_bytes(), lambda xml: xml.replace('<c r="C2" t="s"><v>0</v></c>', cell)
    )
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)
    config = ruxcel.BatchConfig(end_column="C", metadata=metadata)
    selected = ruxcel.BatchConfig(start_row=2, start_column="D", end_column="D", metadata=metadata)

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: .*Report!C2.*shared string index"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=r"^open_read: .*Report!C2.*shared string index"):
        ruxcel.Workbook.open_read(path)
    with pytest.raises(OSError, match=r"^open_edit: .*Report!C2.*shared string index"):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match=r"^open_edit: .*Report!C2.*shared string index"):
        ruxcel.Workbook.open_edit(path)
    for source in (path, data):
        with (
            ruxcel.scan_batches(source, sheet="Report", config=config) as batches,
            pytest.raises(ValueError, match=r"^scan_batches: .*Report!C2.*shared string index"),
        ):
            next(batches)
        with ruxcel.scan_batches(source, sheet="Report", config=selected) as batches:
            assert next(batches).rows[0][0].value == "second"
    assert path.read_bytes() == data


@pytest.mark.parametrize(
    "xml",
    [
        "<sst><si/><si><t>second</t></si>",
        "<sst><si><t><![CDATA[A]]>&foo;</t></si></sst>",
        "<sst><si><t><![CDATA[A]]></t><rPh><t>&foo;</t></rPh></si></sst>",
        "<![CDATA[bad]]><sst><si/></sst>",
        "<sst><si/></sst><![CDATA[bad]]>",
        '<sst><si><t x="&foo;"><![CDATA[A]]></t></si></sst>',
        '<sst><si><t x="a" x="b"><![CDATA[A]]></t></si></sst>',
        '<sst><si><t>A</t><rPh><t x="&foo;"/></rPh></si></sst>',
    ],
    ids=[
        "unclosed",
        "undefined-entity",
        "undefined-phonetic-entity",
        "cdata-before-root",
        "cdata-after-root",
        "attribute-entity",
        "duplicate-attribute",
        "phonetic-attribute-entity",
    ],
)
def test_invalid_shared_strings_xml_rejected_before_edit(xml: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="first")
    data = replace_zip_part(workbook.to_bytes(), "xl/sharedStrings.xml", lambda _: xml)
    config = ruxcel.BatchConfig(end_column="A")

    # Act / Assert
    with pytest.raises(OSError, match=r"open_edit: .*sharedStrings"):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match=r"open_read: .*sharedStrings"):
        ruxcel.Workbook.open_read_bytes(data)
    with (
        ruxcel.scan_batches(data, sheet="Report", config=config) as batches,
        pytest.raises(ValueError, match="sharedStrings"),
    ):
        next(batches)


def test_missing_shared_strings_part_rejects_referenced_index() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("C2", number=1)
    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: _prefixed_sheet(xml.replace('<c r="C2"', '<c r="C2" t="s"')),
    )
    config = ruxcel.BatchConfig(end_column="C")

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: .*Report!C2.*shared string index"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=r"^open_edit: .*Report!C2.*shared string index"):
        ruxcel.Workbook.open_edit_bytes(data)
    with (
        ruxcel.scan_batches(data, sheet="Report", config=config) as batches,
        pytest.raises(ValueError, match=r"^scan_batches: .*Report!C2.*shared string index"),
    ):
        next(batches)


@pytest.mark.parametrize(
    ("name", "conflict"),
    [
        ("xl/sharedStrings.xml", "xl/sharedstrings.xml"),
        ("xl/worksheets/sheet1.xml", "xl/worksheets/Sheet1.xml"),
        ("xl/workbook.xml", "xl/Workbook.xml"),
        ("xl/_rels/workbook.xml.rels", "xl/_rels/Workbook.xml.rels"),
    ],
)
def test_shared_strings_reject_ambiguous_parts(name: str, conflict: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="first")
    report.write("B1", text="second")
    package = BytesIO()
    with ZipFile(BytesIO(workbook.to_bytes())) as source, ZipFile(package, "w") as archive:
        shadow = source.read(name).replace(b"<si><t>second</t></si>", b"")
        archive.writestr(conflict, shadow.replace(b"<v>1</v>", b"<v>99</v>"))
        for part in source.namelist():
            archive.writestr(part, source.read(part))
    data = package.getvalue()
    config = ruxcel.BatchConfig(end_column="B")

    # Act / Assert
    with pytest.raises(OSError, match="duplicate package part"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match="duplicate package part"):
        ruxcel.Workbook.open_edit_bytes(data)
    with (
        ruxcel.scan_batches(data, sheet="Report", config=config) as batches,
        pytest.raises(ValueError, match="duplicate package part"),
    ):
        next(batches)


def test_shared_strings_part_name_case_survives_edit() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="first")
    package = BytesIO()
    with ZipFile(BytesIO(workbook.to_bytes())) as source, ZipFile(package, "w") as archive:
        for part in source.namelist():
            archive.writestr(
                part.replace("sharedStrings.xml", "sharedstrings.xml"),
                source.read(part).replace(b"sharedStrings.xml", b"sharedstrings.xml"),
            )
    data = package.getvalue()
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    edit = ruxcel.Workbook.open_edit_bytes(data)
    edit.worksheet("Report").write("B1", number=3)
    saved = edit.to_bytes()
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = next(batches).rows[0][0]

    # Assert
    assert streamed.value == edit.worksheet("Report").cell("A1").value == "first"
    assert ruxcel.Workbook.open_read_bytes(saved).worksheet("Report").cell("A1").value == "first"
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        assert "xl/sharedstrings.xml" in archive.namelist()
        assert "xl/sharedStrings.xml" not in archive.namelist()


@pytest.mark.parametrize(
    "index", ["<!--index-->0", "0<!--index-->", "<![CDATA[0]]>", "&#48;", "&#x30;"]
)
def test_shared_string_index_uses_xml_character_data(index: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="first")
    data = replace_sheet_xml(
        workbook.to_bytes(), lambda xml: xml.replace("<v>0</v>", f"<v>{index}</v>")
    )
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    read = ruxcel.Workbook.open_read_bytes(data)
    edit = ruxcel.Workbook.open_edit_bytes(data)
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        streamed = next(batches).rows[0][0]
    edit.worksheet("Report").write("B1", number=3)
    saved = edit.to_bytes()

    # Assert
    assert streamed.value == read.worksheet("Report").cell("A1").value == "first"
    assert edit.worksheet("Report").cell("A1").value == "first"
    with ZipFile(BytesIO(saved)) as archive:
        assert f"<v>{index}</v>".encode() in archive.read("xl/worksheets/sheet1.xml")


@pytest.mark.parametrize(
    "extension",
    [
        '<extLst><ext uri="abc"><x:sheetData xmlns:x="urn:other"/></ext></extLst>',
        (
            '<extLst><ext uri="abc"><x:c r="C1" t="s" xmlns:x="urn:other">'
            "<x:v>1</x:v></x:c></ext></extLst>"
        ),
        '<x:c r="C1" t="s" xmlns:x="urn:other"><x:v>1</x:v></x:c>',
    ],
    ids=["nested-sheet-data", "nested-cell", "foreign-cell"],
)
def test_shared_strings_ignore_row_extension(extension: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="first")
    report.write("A2", text="second")
    data = replace_sheet_xml(
        workbook.to_bytes(), lambda xml: xml.replace("</row>", extension + "</row>", 1)
    )
    config = ruxcel.BatchConfig(end_column="C")

    # Act
    read = ruxcel.Workbook.open_read_bytes(data)
    edit = ruxcel.Workbook.open_edit_bytes(data)
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        rows = next(batches).rows
    edit.worksheet("Report").write("D2", number=3)
    saved = edit.to_bytes()

    # Assert
    for book in (read, edit, ruxcel.Workbook.open_read_bytes(saved)):
        sheet = book.worksheet("Report")
        assert sheet.cell("A2").value == "second"
        assert sheet.cell("C1").type is ruxcel.CellType.EMPTY
    assert rows[1][0].value == "second"
    assert rows[0][2].type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(saved)) as archive:
        assert extension.encode() in archive.read("xl/worksheets/sheet1.xml")


@pytest.mark.parametrize("value", ["", "<v>9</v>"])
def test_shared_string_index_validated_after_row_extension(value: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="first")
    report.write("A2", text="second")
    extension = '<extLst><ext uri="abc"><x:sheetData xmlns:x="urn:other"/></ext></extLst>'
    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace("</row>", extension + "</row>", 1).replace("<v>1</v>", value),
    )

    # Act / Assert
    with pytest.raises(OSError, match=r"Report!A2.*shared string index"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=r"Report!A2.*shared string index"):
        ruxcel.Workbook.open_edit_bytes(data)


def test_shared_strings_ignore_unrelated_worksheet_extension() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("C2", text="actual")
    extension = (
        '<extLst><ext uri="urn:example" xmlns:x="urn:other">'
        '<x:sheetData><x:row><x:c r="C2" t="s"><x:v>22</x:v></x:c></x:row></x:sheetData>'
        "</ext></extLst>"
    )
    data = replace_sheet_xml(
        workbook.to_bytes(), lambda xml: xml.replace("</worksheet>", extension + "</worksheet>")
    )

    # Act
    edit = ruxcel.Workbook.open_edit_bytes(data)
    saved = edit.to_bytes()

    # Assert
    assert edit.worksheet("Report").cell("C2").value == "actual"
    with ZipFile(BytesIO(saved)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.findtext(".//{urn:other}c/{urn:other}v") == "22"


def test_scan_batches_resolves_sparse_link_range_inside_selected_columns() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    url = "https://example.com/doc#abc"
    report.write("A2", link=ruxcel.Link(url, "First"))
    report.write("B2", formula="=1+2")
    report.write("B4", text="Fourth")
    report.write("D6", link="https://example.com/other")
    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: _prefixed_sheet(
            xml.replace('ref="A2" r:id', 'ref="A2:B5" r:id').replace(
                'ref="D6" r:id', 'ref="D6:F7" r:id'
            )
        ),
    )
    config = ruxcel.BatchConfig(
        start_row=2, start_column="B", end_column="B", metadata=True, batch_size=2
    )

    # Act
    read = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        cells = [row[0] for batch in batches for row in batch.rows]

    # Assert
    assert len(cells) == 4
    for number, streamed in enumerate(cells, start=2):
        for cell in (read.cell(f"B{number}"), streamed):
            assert cell.type is ruxcel.CellType.LINK
            assert cell.value == cell.link.url == url
            assert cell.link.display_text == ("Fourth" if number == 4 else None)
            with pytest.raises(TypeError):
                _ = cell.formula


def test_link_preserves_empty_fragment_next_to_plain_url() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    urls = ("https://example.com/doc?i=1&j=2#", "https://example.com/doc?i=1&j=2")
    report.write("A1", link=ruxcel.Link(urls[0], "Report"))
    report.write("B1", link=ruxcel.Link(urls[1], "Report"))

    # Act
    data = workbook.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(data).to_bytes()
    sheet = ruxcel.Workbook.open_read_bytes(repeated).worksheet("Report")

    # Assert
    assert (sheet.cell("A1").value, sheet.cell("B1").value) == urls
    for output in (data, repeated):
        assert _link_xml(output) == {"A1": (urls[0], None), "B1": (urls[1], None)}


@pytest.mark.parametrize(
    ("target", "location"),
    [
        ("https://example.com/doc", "section"),
        ("https://example.com/doc", "#section"),
        ("https://example.com/doc#", "section"),
        ("https://example.com/doc#section", "section"),
    ],
)
def test_prefixed_links_move_with_inserted_rows(target: str, location: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", link=ruxcel.Link("https://example.com/doc", "First"))
    report.write("B1", text="Second")
    report.write("C1", text="Jump")
    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: _prefixed_sheet(
            xml.replace(
                '<hyperlink ref="A1" r:id="rId1"/>',
                f'<hyperlink ref="A1:B1" r:id="rId1" location="{location}"/>'
                '<hyperlink ref="C1" location="Report!D4"/>',
            )
        ),
    )
    relations = "xl/worksheets/_rels/sheet1.xml.rels"
    data = replace_zip_part(
        data,
        relations,
        lambda xml: _prefixed_sheet(xml.replace("https://example.com/doc", target)),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.commit()
    config = ruxcel.BatchConfig(start_row=2, end_column="C", metadata=True)

    # Act
    edited.worksheet("Report").insert_rows(1)
    saved = edited.to_bytes()
    repeated = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(repeated).worksheet("Report")
    editable = ruxcel.Workbook.open_edit_bytes(repeated).worksheet("Report")
    with ruxcel.scan_batches(repeated, sheet="Report", config=config) as batches:
        first, second, jump = next(batches).rows[0]

    # Assert
    url = "https://example.com/doc#section"
    for address, label, streamed in (("A2", "First", first), ("B2", "Second", second)):
        for cell in (reopened.cell(address), editable.cell(address), streamed):
            assert cell.type is ruxcel.CellType.LINK
            assert cell.value == cell.link.url == url
            assert cell.link.display_text == label
    for cell in (reopened.cell("C2"), jump):
        assert cell.value == cell.link.url == "Report!D4"
        assert cell.link.display_text == "Jump"
    for output in (saved, repeated):
        assert _link_xml(output) == {"A2:B2": (target, location), "C2": (None, "Report!D4")}


def test_worksheet_writes_links_and_excel_errors() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", link=ruxcel.Link("https://example.com", "Example"))
    worksheet.write("A2", error=ruxcel.ExcelError.NA)
    result = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(result)

    # Assert
    assert worksheet.cell("A1").type is ruxcel.CellType.LINK
    assert worksheet.cell("A1").value == "https://example.com"
    assert worksheet.cell("A1").link.url == "https://example.com"
    assert worksheet.cell("A1").link.display_text == "Example"
    assert reopened.worksheet("Report").cell("A1").link.url == "https://example.com"
    assert reopened.worksheet("Report").cell("A1").link.display_text == "Example"
    assert worksheet.cell("A2").type is ruxcel.CellType.ERROR
    assert worksheet.cell("A2").value == "#N/A"
    assert worksheet.cell("A2").error is ruxcel.ExcelError.NA
    assert reopened.worksheet("Report").cell("A2").error is ruxcel.ExcelError.NA
    with ZipFile(BytesIO(result)) as archive:
        assert b'<c r="A2" t="e"><v>#N/A</v></c>' in archive.read("xl/worksheets/sheet1.xml")
    with pytest.raises(TypeError):
        # The runtime error contract deliberately rejects plain strings here.
        worksheet.write("A3", error="#N/A")  # type: ignore[call-overload]


def test_workbook_opens_existing_file_for_editing(tmp_path: Path) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source_sheet = source.add_worksheet("Report")
    source_sheet.write("A1", text="old")
    source_sheet.write("A2", number=1)
    path = tmp_path / "source.xlsx"
    source.save(path)

    # Act
    workbook = ruxcel.Workbook.open_edit(path)
    worksheet = workbook.worksheet("Report")
    worksheet.write("A1", text="new")
    worksheet.write("A2", number=2)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())
    from_bytes = ruxcel.Workbook.open_edit_bytes(source.to_bytes())

    # Assert
    assert type(workbook) is ruxcel.Workbook
    assert type(from_bytes) is ruxcel.Workbook
    assert reopened.worksheet("Report").cell("A1").value == "new"
    assert reopened.worksheet("Report").cell("A2").number == 2


def test_open_edit_clear_then_write_replaces_sheet_data_and_layout() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source_sheet = source.add_worksheet("Report")
    source_sheet.write("A1", text="old")
    source_sheet.write("B1", link="https://example.com")
    source_sheet.write_matrix(
        "C1",
        [["Header"], ["old row"]],
        table=ruxcel.TableSpec(header_first_row=True, name="Removed"),
    )
    source_sheet.set_column_width("A", 20)
    source_sheet.set_row_height(1, 30)
    source_sheet.freeze_panes(1, 1)
    workbook = ruxcel.Workbook.open_edit_bytes(source.to_bytes())

    # Act
    worksheet = workbook.worksheet("Report")
    worksheet.clear()
    worksheet.write("A1", text="replacement")
    result = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

    # Assert
    assert reopened.cell("A1").value == "replacement"
    assert reopened.cell("B1").type is ruxcel.CellType.EMPTY
    assert reopened.column_width("A") is None
    assert reopened.row_height(1) is None
    assert reopened.frozen_panes() is None
    with ZipFile(BytesIO(result)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        names = archive.namelist()
        relationships = archive.read("xl/worksheets/_rels/sheet1.xml.rels")
        content_types = archive.read("[Content_Types].xml")
    cells = [cell.attrib["r"] for cell in sheet.iter() if cell.tag.endswith("c")]
    assert cells == ["A1"]
    assert not any(element.tag.endswith(("cols", "hyperlink", "pane")) for element in sheet.iter())
    assert not any(name.startswith("xl/tables/") for name in names)
    assert b"/relationships/table" not in relationships
    assert b"/xl/tables/" not in content_types


@pytest.mark.parametrize("prefixed", [False, True], ids=["default", "prefixed"])
def test_open_edit_clear_then_write_on_empty_sheet(prefixed: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").set_column_width("A", 20)
    data = source.to_bytes()
    if prefixed:
        data = replace_sheet_xml(data, _prefixed_sheet)
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    worksheet = workbook.worksheet("Report")
    worksheet.clear()
    worksheet.write("A1", text="replacement")
    output = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert_package_relationships(output)
    assert reopened.cell("A1").value == "replacement"
    with ZipFile(BytesIO(output)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    namespaces = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    assert sheet.find("m:cols", namespaces) is None
    (cell,) = sheet.findall("m:sheetData/m:row/m:c", namespaces)
    assert cell.attrib["r"] == "A1"
    assert cell.findtext("m:is/m:t", namespaces=namespaces) == "replacement"


def _workbook_with_link_ref(reference: str) -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("B2", link="https://old.example.com")
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace('ref="B2" r:id', f'ref="{reference}" r:id'),
    )
    return ruxcel.Workbook.open_edit_bytes(data)


@pytest.mark.parametrize("reference", ["B2:B2", "B2:C2"])
@pytest.mark.parametrize("replacement", ["none", "number", "link"])
def test_clear_replaces_range_hyperlink(reference: str, replacement: str) -> None:
    # Arrange
    workbook = _workbook_with_link_ref(reference)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.range("A2:C2").clear()
    if replacement == "number":
        sheet.write("B2", number=4)
    elif replacement == "link":
        sheet.write("B2", link="https://new.example.com")
    output = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert_package_relationships(output)
    for current in sheet, restored:
        if replacement == "number":
            assert current.cell("B2").number == 4
        elif replacement == "link":
            assert current.cell("B2").link.url == "https://new.example.com"
        else:
            assert current.cell("B2").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        links = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    refs = ["B2"] if replacement == "link" else []
    targets = ["https://new.example.com"] if replacement == "link" else []
    assert [tag.get("ref") for tag in xml.findall(".//{*}hyperlink")] == refs
    assert [rel.get("Target") for rel in links] == targets


@pytest.mark.parametrize("clear", [False, True], ids=["overwrite", "cell-clear"])
@pytest.mark.parametrize("insert", [False, True], ids=["in-place", "shifted"])
def test_clear_keeps_both_parts_of_range_hyperlink(clear: bool, insert: bool) -> None:
    # Arrange
    workbook = _workbook_with_link_ref("B2:G2")
    sheet = workbook.worksheet("Report")

    # Act
    sheet.range("D2:E2").clear()
    if clear:
        sheet.cell("B2").clear()
    else:
        sheet.write("B2", number=4)
    if insert:
        workbook.commit()
        sheet.insert_rows(1)
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    row = 3 if insert else 2
    if clear:
        assert restored.cell(f"B{row}").type is ruxcel.CellType.EMPTY
    else:
        assert restored.cell(f"B{row}").number == 4
    for current in (sheet, restored):
        for column in ("C", "F", "G"):
            assert current.cell(f"{column}{row}").link.url == "https://old.example.com"
        for column in ("D", "E"):
            assert current.cell(f"{column}{row}").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        links = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    (rel,) = links
    assert rel.get("Target") == "https://old.example.com"
    link_id = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
    remaining = [(tag.attrib["ref"], tag.attrib[link_id]) for tag in xml.findall(".//{*}hyperlink")]
    assert sorted(remaining) == [
        (f"C{row}", rel.attrib["Id"]),
        (f"F{row}:G{row}", rel.attrib["Id"]),
    ]


def test_clear_range_hyperlink_after_template_repeat() -> None:
    # Arrange
    source = _workbook_with_link_ref("B2:G2")
    source.worksheet("Report").write_column("A1", ["{{#items}}", "{{ item.name }}", "{{/items}}"])
    workbook = ruxcel.Template.compile(source).render({"items": [{"name": "X"}, {"name": "Y"}]})

    # Act
    workbook.worksheet("Report").range("B2:C2").clear()
    output = workbook.to_bytes()

    # Assert
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        links = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    assert sorted(link.attrib["ref"] for link in xml.findall(".//{*}hyperlink")) == [
        "B1:G1",
        "D2:G2",
    ]
    assert [rel.get("Target") for rel in links] == ["https://old.example.com"]


@pytest.mark.parametrize("clear", [False, True], ids=["overwrite", "cell-clear"])
@pytest.mark.parametrize("variant", ["prefixed", "paired"])
@pytest.mark.parametrize("neighbor", [False, True], ids=["last", "with-neighbor"])
def test_open_edit_removes_cell_hyperlink(clear: bool, variant: str, neighbor: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", link="https://old.example.com")
    if neighbor:
        report.write("B1", link="https://neighbor.example.com")
    rels = "xl/worksheets/_rels/sheet1.xml.rels"
    data = source.to_bytes()
    if variant == "prefixed":
        data = replace_sheet_xml(data, _prefixed_sheet)
        reordered = BytesIO()
        with ZipFile(BytesIO(data)) as original, ZipFile(reordered, "w") as result:
            for name in sorted(original.namelist(), key=lambda name: name != rels):
                result.writestr(name, original.read(name))
        data = reordered.getvalue()
    else:
        data = replace_sheet_xml(
            data,
            lambda xml: xml.replace('r:id="rId1"/>', 'r:id="rId1"></hyperlink>'),
        )
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")
    initial = sheet.cell("A1").link.url

    # Act
    if clear:
        sheet.cell("A1").clear()
    else:
        sheet.write("A1", number=5)
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert initial == "https://old.example.com"
    assert_package_relationships(output)
    expected_type = ruxcel.CellType.EMPTY if clear else ruxcel.CellType.NUMBER
    for current in sheet, reopened:
        assert current.cell("A1").type is expected_type
        if not clear:
            assert current.cell("A1").number == 5
        if neighbor:
            assert current.cell("B1").link.url == "https://neighbor.example.com"
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        relationships = ElementTree.fromstring(archive.read(rels))
    expected_urls = ["https://neighbor.example.com"] if neighbor else []
    assert [item.get("Target") for item in relationships] == expected_urls
    if neighbor:
        (link,) = xml.findall("{*}hyperlinks/{*}hyperlink")
        assert link.get("ref") == "B1"
    else:
        assert xml.find("{*}hyperlinks") is None


_HYPERLINK_REL_TYPE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
)


@pytest.mark.parametrize(
    ("original", "replacement"),
    [
        (None, ""),
        ('Id="rId1"', 'Id="other"'),
        ('Target="https://old.example/"', ""),
        ('Target="https://old.example/"', 'Target=""'),
        (f'Type="{_HYPERLINK_REL_TYPE}"', ""),
        (_HYPERLINK_REL_TYPE, _TABLE_REL_TYPE),
        (_HYPERLINK_REL_TYPE, "https://other.example/hyperlink"),
    ],
    ids=[
        "missing-part",
        "missing-id",
        "missing-target",
        "empty-target",
        "missing-type",
        "wrong-type",
        "foreign-type",
    ],
)
def test_open_rejects_broken_hyperlink_relationship(
    tmp_path: Path, original: str | None, replacement: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    link = ruxcel.Link("https://old.example/", "Keep me")
    workbook.add_worksheet("Data").write("A1", link=link)
    output = BytesIO()
    with ZipFile(BytesIO(workbook.to_bytes())) as source, ZipFile(output, "w") as damaged:
        for name in source.namelist():
            contents = source.read(name)
            if name == _REPORT_RELS:
                if original is None:
                    continue
                contents = contents.replace(original.encode(), replacement.encode())
            damaged.writestr(name, contents)
    data = output.getvalue()
    path = tmp_path / "source.xlsx"
    path.write_bytes(data)

    # Act / Assert
    with pytest.raises(OSError, match="hyperlink relationship rId1"):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match="hyperlink relationship rId1"):
        ruxcel.Workbook.open_edit(path)
    with pytest.raises(OSError, match="hyperlink relationship rId1"):
        ruxcel.Workbook.open_read_bytes(data)
    assert path.read_bytes() == data


@pytest.mark.parametrize("reference", ['ref="A1"', ""], ids=["with-ref", "no-ref"])
def test_open_rejects_broken_hyperlink_relationship_with_location(reference: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Data").write("A1", link="https://old.example/")
    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace(
            '<hyperlink ref="A1" r:id="rId1"/>',
            f'<hyperlink {reference} r:id="unknown" location="section"/>',
        ),
    )

    # Act / Assert
    with pytest.raises(OSError, match="hyperlink relationship unknown"):
        ruxcel.Workbook.open_edit_bytes(data)


@pytest.mark.parametrize(
    ("identifier", "kind", "duplicate_kind"),
    [
        ("rId1", _TABLE_REL_TYPE, None),
        ("", _HYPERLINK_REL_TYPE, None),
        ("   ", _HYPERLINK_REL_TYPE, None),
        ("rId1", _HYPERLINK_REL_TYPE, _HYPERLINK_REL_TYPE),
        ("rId1", _HYPERLINK_REL_TYPE, _TABLE_REL_TYPE),
    ],
    ids=["wrong-type", "empty-id", "blank-id", "duplicate-link", "duplicate-table"],
)
def test_broken_hyperlink_relationship_is_checked_only_when_reading_links(
    identifier: str, kind: str, duplicate_kind: str | None
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    link = ruxcel.Link("https://old.example/#section", "Keep me")
    workbook.add_worksheet("Data").write("A1", link=link)
    data = replace_sheet_xml(
        workbook.to_bytes(), lambda xml: xml.replace('r:id="rId1"', f'r:id="{identifier}"')
    )
    duplicate = ""
    if duplicate_kind:
        duplicate = (
            f'<Relationship Id="rId1" Type="{duplicate_kind}" '
            'Target="https://other.example/" TargetMode="External"/>'
        )
    data = replace_zip_part(
        data,
        _REPORT_RELS,
        lambda xml: (
            xml.replace('Id="rId1"', f'Id="{identifier}"')
            .replace(_HYPERLINK_REL_TYPE, kind)
            .replace("</Relationships>", f"{duplicate}</Relationships>")
        ),
    )
    plain = ruxcel.BatchConfig(end_column="A")
    metadata = ruxcel.BatchConfig(end_column="A", metadata=True)

    # Act
    with ruxcel.scan_batches(data, sheet="Data", config=plain) as batches:
        cell = next(batches).rows[0][0]

    # Assert
    assert cell.type is ruxcel.CellType.TEXT
    assert cell.value == "Keep me"

    # Act / Assert
    with pytest.raises(OSError, match="hyperlink relationship"):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match="hyperlink relationship"):
        ruxcel.Workbook.open_read_bytes(data)
    with (
        ruxcel.scan_batches(data, sheet="Data", config=metadata) as batches,
        pytest.raises(ValueError, match="hyperlink relationship"),
    ):
        next(batches)


def test_open_edit_adds_link_beside_shared_hyperlink_relationship() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Data")
    old, new = "https://old.example/", "https://new.example/"
    sheet.write("A1", link=ruxcel.Link(old, "Keep me"))
    sheet.write_row("C1", ["Section", "Jump"])
    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace(
            "</hyperlinks>",
            '<hyperlink ref="C1" r:id="rId1" location="section"/>'
            '<hyperlink ref="D1" location="Data!A1"/></hyperlinks>',
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)
    config = ruxcel.BatchConfig(end_column="D", metadata=True)

    # Act
    edited.worksheet("Data").write("B1", link=new)
    saved = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Data")
    with ruxcel.scan_batches(saved, sheet="Data", config=config) as batches:
        row = next(batches).rows[0]

    # Assert
    assert _link_xml(saved) == {
        "A1": (old, None),
        "B1": (new, None),
        "C1": (old, "section"),
        "D1": (None, "Data!A1"),
    }
    with ZipFile(BytesIO(saved)) as archive:
        rels = ElementTree.fromstring(archive.read(_REPORT_RELS))
    assert [rel.get("Id") for rel in rels if rel.get("Target") == old] == ["rId1"]
    assert reopened.cell("A1").link.display_text == "Keep me"
    for address, cell, url in zip(
        ("A1", "B1", "C1", "D1"), row, (old, new, f"{old}#section", "Data!A1"), strict=True
    ):
        assert reopened.cell(address).link.url == cell.link.url == url


def test_open_edit_keeps_hyperlink_relationship_shared_with_neighbor() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", link="https://shared.example.com")
    report.write("B1", text="neighbor")
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("</hyperlinks>", '<hyperlink ref="B1" r:id="rId1"/></hyperlinks>'),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Report").cell("A1").clear()
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert_package_relationships(output)
    assert reopened.cell("A1").type is ruxcel.CellType.EMPTY
    assert reopened.cell("B1").link.url == "https://shared.example.com"
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        rels = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    (link,) = xml.findall("{*}hyperlinks/{*}hyperlink")
    assert link.get("ref") == "B1"
    assert [item.get("Target") for item in rels] == ["https://shared.example.com"]


@pytest.mark.parametrize(
    "variant",
    ["default", "prefixed-sheet", "paired", "single-quotes", "prefixed-rels", "large-id"],
)
def test_open_edit_clear_removes_only_source_hyperlink_relationships(variant: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.set_column_width("A", 20)
    report.write("A1", link="https://old.example.com")
    source.add_worksheet("Other").write("A1", link="https://other.example.com")
    part = "xl/worksheets/_rels/sheet1.xml.rels"
    image_id = "rId18446744073709551615" if variant == "large-id" else "image"
    image = (
        f'<Relationship Id="{image_id}" Target="https://example.com/image.png" '
        'TargetMode="External" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"/>'
    )

    def vary_relationships(xml: str) -> str:
        if variant == "paired":
            xml = xml.replace("/>", "></Relationship>")
        elif variant == "single-quotes":
            xml = xml.replace('Id="rId1"', "Id='rId1'")
        xml = xml.replace("</Relationships>", f"{image}</Relationships>")
        if variant == "prefixed-rels":
            return _prefixed_sheet(xml)
        return xml

    data = replace_zip_part(source.to_bytes(), part, vary_relationships)
    if variant == "prefixed-sheet":
        data = replace_sheet_xml(data, _prefixed_sheet)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    initial = sheet.cell("A1").link.url
    sheet.clear()
    sheet.write("B1", number=1)
    cleared = edited.to_bytes()
    sheet.write("C1", link="https://new.example.com")
    replaced = edited.to_bytes()

    # Assert
    assert initial == "https://old.example.com"
    for output, new_link in ((cleared, False), (replaced, True)):
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            relationships = ElementTree.fromstring(archive.read(part))
        assert xml.find("{*}cols") is None
        package = "http://schemas.openxmlformats.org/package/2006/relationships"
        assert all(item.tag == f"{{{package}}}Relationship" for item in relationships)
        targets = {item.attrib["Id"]: item.attrib["Target"] for item in relationships}
        assert targets.pop(image_id) == "https://example.com/image.png"
        book = ruxcel.Workbook.open_read_bytes(output)
        assert book.worksheet("Report").cell("A1").type is ruxcel.CellType.EMPTY
        assert book.worksheet("Report").cell("B1").number == 1
        assert book.worksheet("Other").cell("A1").link.url == "https://other.example.com"
        if new_link:
            (link,) = xml.findall("{*}hyperlinks/{*}hyperlink")
            rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
            assert link.attrib["ref"] == "C1"
            assert targets == {link.attrib[f"{{{rel}}}id"]: "https://new.example.com"}
            assert book.worksheet("Report").cell("C1").link.url == "https://new.example.com"
        else:
            assert xml.find("{*}hyperlinks") is None
            assert targets == {}


def _column_widths(data: bytes) -> list[tuple[int, int, float]]:
    with ZipFile(BytesIO(data)) as archive:
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    return [
        (int(col.attrib["min"]), int(col.attrib["max"]), float(col.attrib["width"]))
        for col in root.findall("{*}cols/{*}col")
    ]


INVALID_COLUMN_ARGUMENTS = (
    ("A0", ValueError),
    ("A1", ValueError),
    ("XFE", ValueError),
    ("a", ValueError),
    ("", ValueError),
    (1, TypeError),
)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize(("invalid", "error"), INVALID_COLUMN_ARGUMENTS)
def test_column_width_rejects_invalid_name_without_changes(
    opened: bool, invalid: str | int, error: type[ValueError] | type[TypeError]
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="Keep")
    report.set_column_width("A", 20)
    report.set_column_width("XFD", 30)
    original = workbook.to_bytes()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(original)
        report = workbook.worksheet("Report")
    widths = report.column_width("A"), report.column_width("XFD")
    set_width: Callable[..., None] = report.set_column_width
    get_width: Callable[..., float | None] = report.column_width

    # Act / Assert
    with pytest.raises(error, match=r"^set_column_width: column.*Report"):
        set_width(invalid, 35)
    with pytest.raises(error, match=r"^column_width: column.*Report"):
        get_width(invalid)
    assert (report.column_width("A"), report.column_width("XFD")) == widths
    assert report.cell("A1").value == "Keep"
    workbook.commit()
    saved = workbook.to_bytes()
    assert_package_relationships(saved)
    columns = _column_widths(saved)
    assert columns == _column_widths(original)
    first, last = columns
    assert first[:2] == (1, 1)
    assert last[:2] == (16_384, 16_384)
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert reopened.cell("A1").value == "Keep"
    assert reopened.column_width("A") == first[2]
    assert reopened.column_width("XFD") == last[2]


@pytest.mark.parametrize("clear", [False, True], ids=["add", "clear-then-add"])
def test_open_edit_writes_column_width_on_prefixed_sheet(clear: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").set_column_width("A", 20)
    data = replace_sheet_xml(source.to_bytes(), _prefixed_sheet)
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    with ZipFile(BytesIO(data)) as archive:
        original = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    (column,) = original.findall(f"{main}cols/{main}col")
    width = float(column.attrib["width"])
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    initial = sheet.column_width("A")
    if clear:
        sheet.clear()
    sheet.set_column_width("B", 12)
    sheet.write("B2", number=2)
    output = edited.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert initial == width
    assert_package_relationships(output)
    assert reopened.column_width("A") == (None if clear else width)
    assert reopened.column_width("B") == 12
    assert reopened.cell("B2").number == 2
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    (cols,) = xml.findall(f"{main}cols")
    assert list(xml).index(cols) < [child.tag for child in xml].index(f"{main}sheetData")
    assert [(col.get("min"), col.get("max")) for col in cols] == (
        [("2", "2")] if clear else [("1", "1"), ("2", "2")]
    )
    assert cols[-1].tag == f"{main}col"
    assert float(cols[-1].attrib["width"]) == 12


@pytest.mark.parametrize("last", [1, 4], ids=["adjacent", "inside-span"])
def test_open_edit_width_preserves_hidden_and_styled_columns(last: int) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    source.add_worksheet("Other").write("A1", number=7, style=ruxcel.Style(number_format="0.000"))
    columns = f'<cols><col min="1" max="{last}" width="20" hidden="1" style="1"/></cols>'
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: _prefixed_sheet(xml.replace("<sheetData/>", f"{columns}<sheetData/>")),
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    sheet.set_column_width("B", 12)
    sheet.write("B1", number=42)
    output = edited.to_bytes()
    report = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    assert_package_relationships(output)
    assert report.cell("B1").number == 42
    assert report.column_width("A") == 20
    assert report.column_width("B") == 12
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    cols = xml.findall(f"{main}cols/{main}col")
    spans = [(col.get("min"), col.get("max")) for col in cols]
    expected = [("1", "1"), ("2", "2")]
    if last == 4:
        expected.append(("3", "4"))
    assert spans == expected
    for col in cols:
        original = int(col.attrib["min"]) <= last
        assert col.get("hidden") == ("1" if original else None)
        assert col.get("style") == ("1" if original else None)
        assert col.get("width") == ("12" if col.get("min") == "2" else "20")


@pytest.mark.parametrize("self_closing", [True, False], ids=["self-closing", "paired"])
@pytest.mark.parametrize("prefixed", [False, True], ids=["default", "prefixed"])
def test_open_edit_writes_first_cell_in_empty_sheet(self_closing: bool, prefixed: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.set_column_width("A", 20)
    report.freeze_panes(1, 1)
    other = source.add_worksheet("Other")
    other.write("A1", number=7, style=ruxcel.Style(number_format="0.000"))
    other.write("B2", link="https://example.com")
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    name = "m:sheetData" if prefixed else "sheetData"
    declaration = f' xmlns:m="{namespace}"' if prefixed else ""
    ending = "/>" if self_closing else f"></{name}>"
    sheet_data = f"<{name}{declaration}{ending}"
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<sheetData/>", sheet_data))
    with ZipFile(BytesIO(data)) as archive:
        xml_data = archive.read("xl/worksheets/sheet1.xml")
        original = ElementTree.fromstring(xml_data)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    unchanged = edited.to_bytes()
    sheet.write("A1", number=42, style=ruxcel.Style(number_format="0.0000"))
    immediate = _number_and_format(sheet.cell("A1"))
    first = edited.to_bytes()
    edited.commit()
    second = edited.to_bytes()

    # Assert
    assert sheet_data.encode() in xml_data
    assert immediate == (42, "0.0000")
    for output, written in ((unchanged, False), (first, True), (second, True)):
        assert_package_relationships(output)
        book = ruxcel.Workbook.open_read_bytes(output)
        assert _number_and_format(book.worksheet("Other").cell("A1")) == (7, "0.000")
        assert book.worksheet("Other").cell("B2").link.url == "https://example.com"
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        for path in ("{*}cols/{*}col", "{*}sheetViews/{*}sheetView/{*}pane"):
            (before,) = original.findall(path)
            (after,) = xml.findall(path)
            assert after.attrib == before.attrib
        (rows,) = xml.findall(f"{{{namespace}}}sheetData")
        cell = book.worksheet("Report").cell("A1")
        if written:
            assert _number_and_format(cell) == (42, "0.0000")
            (row,) = rows
            (entry,) = row
            assert (row.tag, row.attrib["r"]) == (f"{{{namespace}}}row", "1")
            assert (entry.tag, entry.attrib["r"]) == (f"{{{namespace}}}c", "A1")
            assert entry.findtext(f"{{{namespace}}}v") == "42"
        else:
            assert cell.type is ruxcel.CellType.EMPTY
            assert len(rows) == 0


@pytest.mark.parametrize("layout", ["col", "row"])
def test_open_edit_preserves_empty_sheet_layout_attributes(layout: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").set_column_width("A", 20)
    source.add_worksheet("Other").write("A1", number=7, style=ruxcel.Style(number_format="0.000"))
    namespace = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<col ", '<col style="1" hidden="1" ').replace(
            "<sheetData/>",
            f'<sheetData><m:row xmlns:m="{namespace}" r="1" ht="23" customHeight="0"/></sheetData>',
        ),
    )
    with ZipFile(BytesIO(data)) as archive:
        original = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    edited = ruxcel.Workbook.open_edit_bytes(data)
    sheet = edited.worksheet("Report")

    # Act
    unchanged = edited.to_bytes()
    sheet.write("A1", number=1)
    written = edited.to_bytes()

    # Assert
    path = f".//{{{namespace}}}{layout}"
    (before,) = original.findall(path)
    for output in (unchanged, written):
        assert_package_relationships(output)
        with ZipFile(BytesIO(output)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        (after,) = xml.findall(path)
        assert after.attrib == before.attrib
    assert ruxcel.Workbook.open_read_bytes(written).worksheet("Report").cell("A1").number == 1


@pytest.mark.parametrize("variant", ["prefixed", "without-r", "page-margins"])
def test_open_edit_writes_first_link_in_empty_sheet(variant: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    data = source.to_bytes()
    if variant == "prefixed":
        xml = f'<m:worksheet xmlns:m="{main}" xmlns:r="{rel}"><m:sheetData/></m:worksheet>'
        data = replace_sheet_xml(data, lambda _: xml)
    elif variant == "without-r":
        xml = f'<worksheet xmlns="{main}"><sheetData/></worksheet>'
        data = replace_sheet_xml(data, lambda _: xml)
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Report").write("A1", link="https://example.com")
    output = edited.to_bytes()

    # Assert
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    (link,) = sheet.findall(f"{{{main}}}hyperlinks/{{{main}}}hyperlink")
    if variant == "page-margins":
        tags = [element.tag for element in sheet]
        assert tags.index(f"{{{main}}}sheetData") < tags.index(f"{{{main}}}hyperlinks")
        assert tags.index(f"{{{main}}}hyperlinks") < tags.index(f"{{{main}}}pageMargins")
    (target,) = relationships
    assert link.attrib["ref"] == "A1"
    assert link.attrib[f"{{{rel}}}id"] == target.attrib["Id"]
    assert target.attrib["Target"] == "https://example.com"
    assert target.attrib["TargetMode"] == "External"
    reopened = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")
    assert reopened.cell("A1").link.url == "https://example.com"


def test_open_edit_adds_missing_cells_for_all_value_types() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source_sheet = source.add_worksheet("Report")
    source_sheet.write("A1", link="https://old.example.com")
    source_sheet.write("A3", text="later")
    workbook = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    worksheet = workbook.worksheet("Report")

    # Act
    worksheet.write("A1", text="old")
    worksheet.write("B1", text="text")
    worksheet.write("C1", number=2.5)
    worksheet.write("D1", boolean=True)
    worksheet.write("E1", blank=True)
    worksheet.write("A2", date=date(2026, 9, 7))
    worksheet.write("B2", datetime=datetime(2026, 9, 7, 12, 30, tzinfo=UTC))
    worksheet.write("C2", formula="=1+1")
    worksheet.write("D2", link="https://example.com")
    worksheet.write("E2", error=ruxcel.ExcelError.NA)
    result = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

    # Assert
    assert reopened.cell("A1").value == "old"
    assert reopened.cell("B1").value == "text"
    assert reopened.cell("C1").number == 2.5
    assert reopened.cell("D1").boolean is True
    assert reopened.cell("E1").type is ruxcel.CellType.EMPTY
    assert reopened.cell("A2").date == date(2026, 9, 7)
    assert reopened.cell("B2").datetime == datetime.combine(date(2026, 9, 7), time(12, 30))
    assert reopened.cell("C2").formula.expression == "=1+1"
    assert reopened.cell("D2").link.url == "https://example.com"
    assert reopened.cell("E2").error is ruxcel.ExcelError.NA
    with ZipFile(BytesIO(result)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        relationships = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    cells = {cell.attrib["r"]: cell for cell in sheet.iter() if cell.tag.endswith("c")}
    assert {"B1", "A2"}.issubset(cells)
    assert [row.attrib["r"] for row in sheet if row.tag.endswith("sheetData") for row in row] == [
        "1",
        "2",
        "3",
    ]
    assert any(item.attrib.get("Target") == "https://example.com" for item in relationships)


_CONNECTIONS_REL_TYPE = (
    "http://schemas.openxmlformats.org/officeDocument/2006/relationships/connections"
)
_CONNECTIONS_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument.spreadsheetml.connections+xml"
)


def _warning_workbook() -> bytes:
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="Original")
    return workbook.to_bytes()


def _with_connections(data: bytes, target: str, *, part: str | None = None) -> bytes:
    if part is None:
        part = f"xl/{target}"
    data = replace_zip_part(
        data,
        "[Content_Types].xml",
        lambda xml: xml.replace(
            "</Types>",
            f'<Override PartName="/{part}" ContentType="{_CONNECTIONS_CONTENT_TYPE}"/></Types>',
        ),
    )
    data = replace_zip_part(
        data,
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace(
            "</Relationships>",
            f'<Relationship Id="rId900" Type="{_CONNECTIONS_REL_TYPE}" Target="{target}"/>'
            "</Relationships>",
        ),
    )
    package = BytesIO(data)
    with ZipFile(package, "a") as archive:
        archive.writestr(
            part,
            '<connections xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<connection id="1" name="Example" type="1" refreshedVersion="6">'
            '<dbPr connection="DSN=Example" command="SELECT 1"/>'
            "</connection></connections>",
        )
    return package.getvalue()


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
@pytest.mark.parametrize("as_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize(
    ("parts", "disabled"),
    [
        pytest.param(("connections.xml",), False, id="connections"),
        pytest.param(("custom/refs.xml",), False, id="custom-connections"),
        pytest.param(("CUSTOM/refs.xml",), False, id="mixed-case-connections"),
        pytest.param(("connections.xml",), True, id="connections-disabled"),
        pytest.param(("custom/refs.xml",), True, id="custom-connections-disabled"),
        pytest.param(("custom/refs.xml", "chart", "drawing"), False, id="connections-and-drawings"),
        pytest.param(("chart",), False, id="chart"),
        pytest.param(("drawing",), False, id="drawing"),
        pytest.param(("slicer",), False, id="slicer"),
        pytest.param(("activeX",), False, id="activeX"),
        pytest.param(("slicer", "activeX"), True, id="slicer-and-activeX-disabled"),
        pytest.param(("chart", "drawing"), False, id="both"),
        pytest.param(("chart", "drawing"), True, id="disabled"),
        pytest.param((), False, id="plain"),
    ],
)
def test_open_unsupported_ooxml_warning(
    operation: str,
    as_path: bool,
    parts: tuple[str, ...],
    disabled: bool,
    tmp_path: Path,
) -> None:
    # Arrange
    data = _warning_workbook()
    for target in ("connections.xml", "custom/refs.xml", "CUSTOM/refs.xml"):
        if target in parts:
            data = _with_connections(data, target, part=f"xl/{target.lower()}")
    package = BytesIO(data)
    if parts:
        with ZipFile(package, "a") as archive:
            if "chart" in parts:
                archive.writestr("xl/charts/chart1.xml", "<chartSpace/>")
            if "drawing" in parts:
                archive.writestr("xl/drawings/drawing1.xml", "<wsDr/>")
            if "slicer" in parts:
                archive.writestr("xl/slicers/slicer1.xml", "<slicers/>")
            if "activeX" in parts:
                archive.writestr("xl/activeX/activeX1.xml", "<control/>")

    source: bytes | Path = package.getvalue()
    if as_path:
        source = tmp_path / "source.xlsx"
        source.write_bytes(package.getvalue())
    method = operation if as_path else f"{operation}_bytes"
    open_workbook = getattr(ruxcel.Workbook, method)
    options: tuple[ruxcel.OpenOptions, ...] = ()
    if disabled:
        options = (ruxcel.OpenOptions(warn_on_unsupported_artifacts=False),)

    # Act
    with warnings.catch_warnings(record=True, action="always") as captured:
        opened = open_workbook(source, *options)
    restored = opened.render({}) if operation == "open_template" else opened

    # Assert
    if parts and not disabled:
        (warning,) = captured
        assert warning.category is UserWarning
        assert str(warning.message) == f"{method}: unsupported OOXML artifacts may not round-trip"
    else:
        assert not captured
    assert restored.worksheet("Report").cell("A1").value == "Original"


@pytest.mark.parametrize(
    ("kind", "mode", "warns"),
    [
        pytest.param(
            "http://purl.oclc.org/ooxml/officeDocument/relationships/connections",
            "Internal",
            True,
            id="strict",
        ),
        pytest.param(
            "https://example.org/relationships/connections", "Internal", False, id="foreign"
        ),
        pytest.param(_CONNECTIONS_REL_TYPE, "External", False, id="external-target"),
    ],
)
def test_connections_warning_requires_internal_workbook_relationship(
    kind: str,
    mode: str,
    warns: bool,
) -> None:
    # Arrange
    data = replace_zip_part(
        _with_connections(_warning_workbook(), "connections.xml"),
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace(
            f'Type="{_CONNECTIONS_REL_TYPE}"', f'Type="{kind}" TargetMode="{mode}"'
        ),
    )

    # Act
    with warnings.catch_warnings(record=True, action="always") as captured:
        opened = ruxcel.Workbook.open_read_bytes(data)

    # Assert
    assert_package_relationships(data)
    assert [warning.category for warning in captured] == ([UserWarning] if warns else [])
    assert opened.worksheet("Report").cell("A1").value == "Original"


def test_ignore_nested_connections_relationship() -> None:
    # Arrange
    data = replace_zip_part(
        _with_connections(_warning_workbook(), "connections.xml"),
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace(
            '<Relationship Id="rId900"',
            '<Relationship Id="rId901" Type="https://example.org/ref" Target="connections.xml">'
            '<Relationship Id="rId900"',
        ).replace("</Relationships>", "</Relationship></Relationships>"),
    )

    # Act
    with warnings.catch_warnings(record=True, action="always") as captured:
        opened = ruxcel.Workbook.open_read_bytes(data)

    # Assert
    assert not captured
    assert opened.worksheet("Report").cell("A1").value == "Original"


@pytest.mark.parametrize(
    ("target", "part"),
    [
        ("connections.xml", "xl/connections.xml"),
        ("custom/refs.xml", "xl/custom/refs.xml"),
        pytest.param("CUSTOM/refs.xml", "xl/custom/refs.xml", id="mixed-case-target"),
        pytest.param("custom/refs.xml", "xl/CUSTOM/Refs.xml", id="mixed-case-zip"),
    ],
)
def test_edit_preserves_connections(target: str, part: str) -> None:
    # Arrange
    data = _with_connections(_warning_workbook(), target, part=part)
    with ZipFile(BytesIO(data)) as source:
        original = source.read(part)
    options = ruxcel.OpenOptions(warn_on_unsupported_artifacts=False)
    edited = ruxcel.Workbook.open_edit_bytes(data, options)

    # Act
    unchanged = edited.to_bytes()
    edited.worksheet("Report").write("B1", text="Edited")
    saved = edited.to_bytes()
    repeated = edited.to_bytes()

    # Assert
    for package, neighbor in (
        (data, ""),
        (unchanged, ""),
        (saved, "Edited"),
        (repeated, "Edited"),
    ):
        # The general check requires identical spelling. Check both names explicitly below.
        if part == f"xl/{target}":
            assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            matches = [name for name in archive.namelist() if name.lower() == part.lower()]
            assert matches == [part]
            assert archive.read(part) == original
            types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
            rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        (override,) = types.findall(f'{{*}}Override[@PartName="/{part}"]')
        assert override.attrib["ContentType"] == _CONNECTIONS_CONTENT_TYPE
        (relationship,) = rels.findall('{*}Relationship[@Id="rId900"]')
        assert relationship.attrib["Type"] == _CONNECTIONS_REL_TYPE
        assert relationship.attrib["Target"] == target
        assert relationship.get("TargetMode", "Internal") == "Internal"
        with warnings.catch_warnings(record=True, action="always") as captured:
            reopened = ruxcel.Workbook.open_read_bytes(package)
        assert [warning.category for warning in captured] == [UserWarning]
        sheet = reopened.worksheet("Report")
        assert sheet.cell("A1").value == "Original"
        assert sheet.cell("B1").value == neighbor


def _isolated_ruxcel_command(script: str, *args: str) -> list[str]:
    # -I ignores the PYTHONPATH that selects the wheel or sdist under test.
    bootstrap = """
import sys
from pathlib import Path

expected = Path(sys.argv.pop(1))
sys.path.insert(0, str(expected.parent.parent))
import ruxcel

assert Path(ruxcel.__file__).resolve() == expected, (ruxcel.__file__, expected)
"""
    package_file = str(Path(ruxcel.__file__).resolve())
    return [sys.executable, "-I", "-c", bootstrap + script, package_file, *args]


@pytest.mark.skipif(sys.platform != "linux", reason="Requires Linux address space limits")
@pytest.mark.parametrize(
    ("formulas", "expected"),
    [(False, b"first last\n"), (True, b"=1 =B2+1\n")],
    ids=["text", "uncached-formulas"],
)
def test_open_sparse_worksheet_under_address_space_limit(
    tmp_path: Path,
    formulas: bool,
    expected: bytes,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if formulas:
        sheet.write("B2", formula="=1")
        sheet.write("C3", formula="=B2+1")
    else:
        sheet.write("B2", text="first")
        sheet.write("C3", text="last")

    data = replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace("C3", "XFD2049").replace('<row r="3"', '<row r="2049"'),
    )
    # A dense rectangle would exceed the child's hard limit before any gaps are filled.
    script = """
import resource

resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
limit = 256 * 1024 * 1024
resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
sheet = ruxcel.Workbook.open_read_bytes(sys.stdin.buffer.read()).worksheet("Report")
print(sheet.cell("B2").value, sheet.cell("XFD2049").value)
"""

    # Act
    result = subprocess.run(
        _isolated_ruxcel_command(script),
        cwd=tmp_path,
        env={},
        input=data,
        capture_output=True,
        check=False,
        timeout=15,
    )

    # Assert
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected


@pytest.mark.parametrize("from_path", [False, True], ids=["bytes", "path"])
def test_open_sparse_worksheet_round_trip(tmp_path: Path, from_path: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("D5", text="{{ root.name }}")
    sheet.write("K7", formula=ruxcel.Formula("=3+4", 7))
    sheet.write("E12", blank=True, style=ruxcel.Style(number_format="0.000"))
    sheet.write("J19", date=date(2026, 9, 7))
    sheet.write("F23", link=ruxcel.Link("https://example.com", "Details"))
    sheet.write("AX64", formula="=K7*2")
    data = workbook.to_bytes()
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)

    # Act
    if from_path:
        reader = ruxcel.Workbook.open_read(path)
        edited = ruxcel.Workbook.open_edit(path)
        template = ruxcel.Workbook.open_template(path)
    else:
        reader = ruxcel.Workbook.open_read_bytes(data)
        edited = ruxcel.Workbook.open_edit_bytes(data)
        template = ruxcel.Workbook.open_template_bytes(data)

    edited.worksheet("Report").write("D5", text="Edited")
    rendered = template.render({"name": "Rendered"})
    saved = [(data, "{{ root.name }}")]
    for book, name in ((edited, "Edited"), (rendered, "Rendered")):
        saved.append((book.to_bytes(), name))
        book.commit()
        saved.append((book.to_bytes(), name))

    # Assert
    readings = [
        (reader.worksheet("Report"), "{{ root.name }}"),
        (edited.worksheet("Report"), "Edited"),
        (rendered.worksheet("Report"), "Rendered"),
    ]
    for package, name in saved:
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        cells = {cell.attrib["r"]: cell for cell in xml.findall(".//{*}c")}
        assert set(cells) == {"D5", "K7", "E12", "J19", "F23", "AX64"}
        assert cells["K7"].findtext("{*}f") == "3+4"
        assert cells["K7"].findtext("{*}v") == "7"
        assert cells["AX64"].findtext("{*}f") == "K7*2"
        assert cells["AX64"].find("{*}v") is None

        readings.append((ruxcel.Workbook.open_read_bytes(package).worksheet("Report"), name))

    for restored, name in readings:
        assert restored.cell("D5").value == name
        assert restored.cell("E12").type is ruxcel.CellType.EMPTY
        assert restored.cell("E12").style.number_format == "0.000"
        assert restored.cell("J19").date == date(2026, 9, 7)
        assert restored.cell("F23").link.url == "https://example.com"
        assert restored.cell("F23").link.display_text == "Details"
        assert restored.cell("K7").formula.expression == "=3+4"
        assert restored.cell("K7").formula.cached_value == 7
        assert restored.cell("AX64").formula.expression == "=K7*2"
        assert not restored.cell("AX64").formula.has_cached_value
        for address in ("A1", "K8", "AW64"):
            assert restored.cell(address).type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize(
    "cell",
    ['<c r="X31" t="unsupported"><v>1</v></c>', '<c r="X31"><f>4&invalid;3</f></c>'],
    ids=["invalid-value-type", "invalid-formula-entity"],
)
def test_open_sparse_worksheet_rejects_invalid_cell(cell: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    rows = f'<sheetData><row r="2"><c r="B2"><v>1</v></c></row><row r="31">{cell}</row></sheetData>'
    data = replace_sheet_xml(workbook.to_bytes(), lambda xml: xml.replace("<sheetData/>", rows))

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read:"):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=r"^open_edit:"):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match=r"^open_template:"):
        ruxcel.Workbook.open_template_bytes(data)


def _depth_17_extension(leaf: str = "<c/>") -> str:
    return (
        '<extLst><ext uri="urn:custom"><a xmlns="urn:custom">'
        + "<d>" * 12
        + leaf
        + "</d>" * 12
        + "</a></ext></extLst>"
    )


def load_limit_package(
    *, extension: str = "xml", leaf: str = "<c/>", ratio: int = 10, extra_byte: bool = False
) -> bytes:
    source = ruxcel.Workbook.new()
    source.add_worksheet("Sales").write("B2", text="Original")
    strings_part = f"sharedStrings.{extension}"
    output = BytesIO()
    with ZipFile(BytesIO(source.to_bytes())) as before, ZipFile(output, "w") as after:
        for name in before.namelist():
            contents = before.read(name)
            if name == "xl/sharedStrings.xml":
                name = f"xl/{strings_part}"
                extension_xml = _depth_17_extension(leaf).encode()
                contents = contents.replace(b"</sst>", extension_xml + b"</sst>")
            if name in ("[Content_Types].xml", "xl/_rels/workbook.xml.rels"):
                contents = contents.replace(b"sharedStrings.xml", strings_part.encode())
            if name == "[Content_Types].xml":
                contents = contents.replace(
                    b"</Types>",
                    b'<Default Extension="bin" ContentType="application/octet-stream"/></Types>',
                )
            after.writestr(name, contents)
        # Other parts are stored. Choose the exact ratio for the local DEFLATE encoder.
        for size in range(4 * ratio, 17 * ratio, ratio):
            payload = b"<" * (size + extra_byte)
            if len(zlib.compress(payload, wbits=-15)) * ratio == size:
                break
        else:
            raise AssertionError(f"Could not construct a {ratio}:1 ZIP entry")
        after.writestr("payload.bin", payload, compress_type=ZIP_DEFLATED)
    return output.getvalue()


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
@pytest.mark.parametrize("as_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize(("extension", "leaf"), [("xml", "<c/>"), ("XML", "<c></c>")])
def test_open_load_limits(
    operation: str, as_path: bool, extension: str, leaf: str, tmp_path: Path
) -> None:
    # Arrange
    data = load_limit_package(extension=extension, leaf=leaf)
    with ZipFile(BytesIO(data)) as archive:
        total = sum(len(archive.read(name)) for name in archive.namelist())
        payload = archive.getinfo("payload.bin")
        assert payload.file_size == 10 * payload.compress_size
    limits = {
        "max_compressed_bytes": len(data),
        "max_uncompressed_bytes": total,
        "max_compression_ratio": 10,
        "max_xml_depth": 17,
    }
    source: bytes | Path = data
    if as_path:
        source = tmp_path / "source.xlsx"
        source.write_bytes(data)
    open_workbook = getattr(ruxcel.Workbook, operation if as_path else f"{operation}_bytes")

    # Act
    opened = open_workbook(source, ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(**limits)))
    workbook = opened.render({}) if operation == "open_template" else opened

    # Assert
    assert workbook.worksheet("Sales").cell("B2").value == "Original"

    # Act / Assert
    for parameter, reason in [
        ("max_compressed_bytes", "XLSX exceeds compressed size limit"),
        ("max_uncompressed_bytes", "XLSX exceeds uncompressed size limit"),
        ("max_compression_ratio", "XLSX exceeds compression ratio limit"),
        ("max_xml_depth", "XML exceeds nesting depth limit"),
    ]:
        lower = ruxcel.LoadLimits(**(limits | {parameter: limits[parameter] - 1}))
        with pytest.raises(OSError, match=rf"^{operation}: {reason}$"):
            open_workbook(source, ruxcel.OpenOptions(load_limits=lower))


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
@pytest.mark.parametrize("as_path", [False, True], ids=["bytes", "path"])
def test_default_load_limits_reject_highly_compressed_text(
    operation: str, as_path: bool, tmp_path: Path
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    text = "a" * 32_767
    workbook.add_worksheet("Data").write("A1", text=text)
    data = workbook.to_bytes()
    with ZipFile(BytesIO(data)) as archive:
        strings = archive.getinfo("xl/sharedStrings.xml")
        ratio = ceil(strings.file_size / strings.compress_size)
        assert ratio > 100
        assert ElementTree.fromstring(archive.read(strings)).findtext("{*}si/{*}t") == text
    source: bytes | Path = data
    if as_path:
        source = tmp_path / "source.xlsx"
        source.write_bytes(data)
    open_workbook = getattr(ruxcel.Workbook, operation if as_path else f"{operation}_bytes")
    quiet = ruxcel.OpenOptions(warn_on_unsupported_artifacts=False, load_limits=None)
    trusted = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_compression_ratio=ratio))
    error = rf"^{operation}: XLSX exceeds compression ratio limit$"

    # Act / Assert
    with pytest.raises(OSError, match=error):
        open_workbook(source)
    with pytest.raises(OSError, match=error):
        open_workbook(source, quiet)

    # Act
    opened = open_workbook(source, trusted)
    restored = opened.render({}) if operation == "open_template" else opened

    # Assert
    assert_package_relationships(data)
    assert restored.worksheet("Data").cell("A1").value == text


def test_load_limits_keep_default_ratio_and_xml_depth() -> None:
    # Arrange
    extra_levels = 128 - 17  # The fixture places its leaf at depth 17.
    leaf = "<c>" * extra_levels + "<c/>" + "</c>" * extra_levels
    data = load_limit_package(leaf=leaf, ratio=100)
    deeper = load_limit_package(leaf=f"<c>{leaf}</c>", ratio=100)
    higher_ratio = load_limit_package(leaf=leaf, ratio=100, extra_byte=True)
    options = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_compressed_bytes=65_536))

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data, options)

    # Assert
    assert_package_relationships(data)
    assert_package_relationships(deeper)
    assert_package_relationships(higher_ratio)
    assert opened.worksheet("Sales").cell("B2").value == "Original"

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: XML exceeds nesting depth limit$"):
        ruxcel.Workbook.open_read_bytes(deeper, options)
    with pytest.raises(OSError, match=r"^open_read: XLSX exceeds compression ratio limit$"):
        ruxcel.Workbook.open_read_bytes(higher_ratio, options)


def test_open_load_limits_count_actual_part_bytes() -> None:
    # Arrange
    data = bytearray(load_limit_package(extra_byte=True))
    with ZipFile(BytesIO(data)) as archive:
        total = sum(len(archive.read(name)) for name in archive.namelist())
        payload = archive.getinfo("payload.bin")
        assert payload.file_size == 10 * payload.compress_size + 1
    # Understate the last part by one byte in both ZIP headers.
    for offset in (payload.header_offset + 22, data.rindex(b"PK\x01\x02") + 24):
        data[offset : offset + 4] = (payload.file_size - 1).to_bytes(4, "little")
    package = bytes(data)
    size = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_uncompressed_bytes=total - 1))
    ratio = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_compression_ratio=10))

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: XLSX exceeds uncompressed size limit$"):
        ruxcel.Workbook.open_read_bytes(package, size)
    with pytest.raises(OSError, match=r"^open_read: XLSX exceeds compression ratio limit$"):
        ruxcel.Workbook.open_read_bytes(package, ratio)


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
def test_load_limits_reject_inflated_compressed_size(operation: str) -> None:
    # Arrange
    data = bytearray(load_limit_package(extra_byte=True))
    with ZipFile(BytesIO(data)) as archive:
        payload = archive.getinfo("payload.bin")
        assert payload.file_size == 10 * payload.compress_size + 1
    # Count one byte after the DEFLATE stream in both ZIP headers.
    for offset in (payload.header_offset + 18, data.rindex(b"PK\x01\x02") + 20):
        data[offset : offset + 4] = (payload.compress_size + 1).to_bytes(4, "little")
    options = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_compression_ratio=10))
    open_workbook = getattr(ruxcel.Workbook, f"{operation}_bytes")

    # Act / Assert
    with pytest.raises(OSError, match=rf"^{operation}: XLSX exceeds compression ratio limit$"):
        open_workbook(bytes(data), options)


def test_load_limits_check_deflate_crc() -> None:
    # Arrange
    data = bytearray(load_limit_package())
    with ZipFile(BytesIO(data)) as archive:
        payload = archive.getinfo("payload.bin")
    for offset in (payload.header_offset + 14, data.rindex(b"PK\x01\x02") + 16):
        data[offset] ^= 1

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: invalid XLSX: .*CRC"):
        ruxcel.Workbook.open_read_bytes(bytes(data))


def test_load_limits_accept_deflate_with_data_descriptors() -> None:
    # Arrange
    class NonSeekableOutput(BytesIO):
        @override
        def seek(self, offset: int, whence: int = 0, /) -> int:
            raise OSError("not seekable")

    output = NonSeekableOutput()
    with (
        ZipFile(BytesIO(load_limit_package())) as source,
        ZipFile(output, "w", compression=ZIP_DEFLATED) as archive,
    ):
        for name in source.namelist():
            archive.writestr(name, source.read(name))
    data = output.getvalue()
    with ZipFile(BytesIO(data)) as saved:
        assert all(part.flag_bits & 8 for part in saved.infolist())

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data)

    # Assert
    assert opened.worksheet("Sales").cell("B2").value == "Original"


@pytest.mark.parametrize(
    "declaration",
    [
        '<Default Extension="DAT" ContentType="application/xml"/>',
        '<Override PartName="/custom.dat" ContentType="application/x-custom+xml"/>',
    ],
    ids=["default", "override"],
)
def test_depth_limit_follows_xml_content_type(declaration: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("B2", text="Original")
    binary = '<Override PartName="/raw.dat" ContentType="application/octet-stream"/>'
    data = replace_zip_part(
        workbook.to_bytes(),
        "[Content_Types].xml",
        lambda xml: xml.replace("</Types>", declaration + binary + "</Types>"),
    )
    output = BytesIO(data)
    with ZipFile(output, "a") as archive:
        archive.writestr("raw.dat", b"\x00\xff<")
        archive.writestr("custom.dat", "<root>" + _depth_17_extension() + "</root>")
    exact = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=17))
    lower = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act
    opened = ruxcel.Workbook.open_read_bytes(output.getvalue(), exact)

    # Assert
    assert opened.worksheet("Sales").cell("B2").value == "Original"

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: XML exceeds nesting depth limit$"):
        ruxcel.Workbook.open_read_bytes(output.getvalue(), lower)


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
@pytest.mark.parametrize(
    ("drawing", "extension"),
    [
        ("vmlDrawing1.vml", "rels"),
        ("drawing", "rels"),
        ("drawing", "RELS"),
        ("drawing", "ReLs"),
    ],
)
def test_vml_depth_limit(operation: str, drawing: str, extension: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", number=1)
    vml = (
        '<xml xmlns:v="urn:schemas-microsoft-com:vml">'
        + "<v:group>" * 15
        + "<v:shape/>"
        + "</v:group>" * 15
        + "</xml>"
    )
    if drawing.endswith(".vml"):
        declaration = (
            '<Default Extension="vml" '
            'ContentType="application/vnd.openxmlformats-officedocument.vmlDrawing"/>'
        )
    else:
        declaration = (
            f'<Override PartName="/xl/drawings/{drawing}" ContentType="application/octet-stream"/>'
        )
    data = replace_zip_part(
        workbook.to_bytes(),
        "[Content_Types].xml",
        lambda xml: xml.replace("</Types>", declaration + "</Types>"),
    )
    data = replace_sheet_xml(
        data, lambda xml: xml.replace("</worksheet>", '<legacyDrawing r:id="rId1"/></worksheet>')
    )
    output = BytesIO(data)
    with ZipFile(output, "a") as archive:
        archive.writestr(f"xl/drawings/{drawing}", vml)
        archive.writestr(
            f"xl/worksheets/_rels/sheet1.xml.{extension}",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f'<Relationship Id="rId1" Target="../drawings/{drawing}" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/vmlDrawing"/>'
            "</Relationships>",
        )
    open_workbook = getattr(ruxcel.Workbook, f"{operation}_bytes")
    exact = ruxcel.OpenOptions(False, ruxcel.LoadLimits(max_xml_depth=17))
    lower = ruxcel.OpenOptions(False, ruxcel.LoadLimits(max_xml_depth=16))

    # Act
    opened = open_workbook(output.getvalue(), exact)
    restored = opened.render({}) if operation == "open_template" else opened

    # Assert
    assert restored.worksheet("Sales").cell("A1").number == 1

    # Act / Assert
    with pytest.raises(OSError, match=rf"^{operation}: XML exceeds nesting depth limit$"):
        open_workbook(output.getvalue(), lower)


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
@pytest.mark.parametrize("binary_override", [False, True], ids=["xml", "binary"])
@pytest.mark.parametrize(
    ("part", "mime"),
    [
        (
            "xl/metadata.xml",
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheetMetadata+xml",
        ),
        ("docProps/core.xml", "application/vnd.openxmlformats-package.core-properties+xml"),
        (
            "docProps/app.xml",
            "application/vnd.openxmlformats-officedocument.extended-properties+xml",
        ),
    ],
)
def test_workbook_metadata_depth_limit(
    operation: str, binary_override: bool, part: str, mime: str
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", formula=ruxcel.Formula("=SEQUENCE(2)", "001"))
    directory, filename = part.rsplit("/", 1)
    output = BytesIO()
    with ZipFile(BytesIO(workbook.to_bytes())) as source, ZipFile(output, "w") as archive:
        for name in source.namelist():
            contents = source.read(name)
            if name == part:
                name = f"{directory}/information"
                end = contents.rindex(b"</")
                contents = contents[:end] + _depth_17_extension().encode() + contents[end:]
            if name in ("[Content_Types].xml", "xl/_rels/workbook.xml.rels", "_rels/.rels"):
                contents = contents.replace(filename.encode(), b"information")
            if name == "[Content_Types].xml" and binary_override:
                contents = contents.replace(mime.encode(), b"application/octet-stream")
            archive.writestr(name, contents)
    data = output.getvalue()
    open_workbook = getattr(ruxcel.Workbook, f"{operation}_bytes")
    exact = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=17))
    lower = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act
    opened = open_workbook(data, exact)
    restored = opened.render({}) if operation == "open_template" else opened

    # Assert
    assert restored.worksheet("Sales").cell("A1").formula.cached_value == "001"

    # Act / Assert
    with pytest.raises(OSError, match=rf"^{operation}: XML exceeds nesting depth limit$"):
        open_workbook(data, lower)


@pytest.mark.parametrize("valid_mime", [True, False], ids=["records", "binary"])
def test_depth_limit_follows_nested_pivot_relationship(valid_mime: bool) -> None:
    # Arrange
    output = BytesIO()
    with ZipFile(BytesIO(_sales_pivot_package())) as source, ZipFile(output, "w") as archive:
        for name in source.namelist():
            contents = source.read(name)
            if name == "xl/pivotCache/_rels/pivotCacheDefinition1.xml.rels":
                name = "xl/pivotCache/_RELS/pivotCacheDefinition1.xml.ReLs"
                contents = contents.replace(b"pivotCacheRecords1.xml", b"records")
            elif name == "[Content_Types].xml":
                contents = contents.replace(b"pivotCacheRecords1.xml", b"records")
                if not valid_mime:
                    contents = contents.replace(
                        b"application/vnd.openxmlformats-officedocument.spreadsheetml.pivotCacheRecords+xml",
                        b"application/octet-stream",
                    )
            elif name == "xl/pivotCache/pivotCacheRecords1.xml":
                name = "xl/pivotCache/records"
                records = _depth_17_extension().encode()
                contents = contents.replace(b"/>", b">" + records + b"</pivotCacheRecords>")
            archive.writestr(name, contents)
    data = output.getvalue()
    exact = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=17))
    lower = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: XML exceeds nesting depth limit$"):
        ruxcel.Workbook.open_read_bytes(data, lower)

    if not valid_mime:
        with pytest.raises(OSError, match="invalid Pivot package: records content type"):
            ruxcel.Workbook.open_read_bytes(data, exact)
        return

    # Act
    restored = ruxcel.Workbook.open_read_bytes(data, exact)

    # Assert
    assert restored.worksheet("Report").cell("A2").number == 1


def _with_binary_override(part: str, contents: bytes, relationship_type: str | None) -> bytes:
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", number=1)
    declaration = f'<Override PartName="/{part}" ContentType="application/octet-stream"/>'
    data = replace_zip_part(
        workbook.to_bytes(),
        "[Content_Types].xml",
        lambda xml: xml.replace("</Types>", declaration + "</Types>"),
    )
    if relationship_type:
        relationship = f'<Relationship Id="rIdCustom" Target="/{part}" Type="{relationship_type}"/>'
        data = replace_zip_part(
            data,
            "xl/_rels/workbook.xml.rels",
            lambda xml: xml.replace("</Relationships>", relationship + "</Relationships>"),
        )
    output = BytesIO(data)
    with ZipFile(output, "a") as archive:
        archive.writestr(part, contents)
    return output.getvalue()


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
@pytest.mark.parametrize("relationship", [None, "urn:custom"])
@pytest.mark.parametrize("name", ["raw.XML", "raw.RELS", "raw.VML"])
def test_depth_limit_ignores_binary_part_with_xml_extension(
    operation: str, relationship: str | None, name: str
) -> None:
    # Arrange
    data = _with_binary_override(name, b"\x00\xff<", relationship)
    open_workbook = getattr(ruxcel.Workbook, f"{operation}_bytes")

    # Act
    opened = open_workbook(data)
    restored = opened.render({}) if operation == "open_template" else opened

    # Assert
    assert restored.worksheet("Sales").cell("A1").number == 1


@pytest.mark.parametrize(
    "duplicate",
    [
        (
            '<Default Extension="dat" ContentType="application/xml"/>'
            '<Default Extension="DAT" ContentType="application/octet-stream"/>'
        ),
        '<Override PartName="/CUSTOM.dat" ContentType="application/xml"/>',
    ],
    ids=["default", "override"],
)
def test_load_limits_reject_duplicate_content_types(duplicate: str) -> None:
    # Arrange
    data = replace_zip_part(
        _with_binary_override("custom.dat", b"<a/>", None),
        "[Content_Types].xml",
        lambda xml: xml.replace("</Types>", duplicate + "</Types>"),
    )

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_read: .*duplicate content type"):
        ruxcel.Workbook.open_read_bytes(data)


@pytest.mark.parametrize("operation", ["open_read", "open_edit", "open_template"])
@pytest.mark.parametrize("target", ["foo.dat", "FOO.dat"])
def test_shared_strings_depth_limit_overrides_binary_type(operation: str, target: str) -> None:
    # Arrange
    data = _with_binary_override(
        "xl/foo.dat",
        ("<sst>" + _depth_17_extension() + "</sst>").encode(),
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings",
    )
    data = replace_zip_part(
        data, "xl/_rels/workbook.xml.rels", lambda xml: xml.replace("foo.dat", target)
    )
    open_workbook = getattr(ruxcel.Workbook, f"{operation}_bytes")
    exact = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=17))
    lower = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act
    opened = open_workbook(data, exact)
    restored = opened.render({}) if operation == "open_template" else opened

    # Assert
    assert restored.worksheet("Sales").cell("A1").number == 1

    # Act / Assert
    with pytest.raises(OSError, match=rf"^{operation}: XML exceeds nesting depth limit$"):
        open_workbook(data, lower)


def test_table_depth_limit_follows_relationship_despite_binary_content_type() -> None:
    # Arrange
    output = BytesIO()
    with ZipFile(BytesIO(_report_with_orders_and_units())) as before, ZipFile(output, "w") as after:
        for name in before.namelist():
            contents = before.read(name)
            if name == "xl/tables/table1.xml":
                name = "xl/tables/orders.dat"
                extension = _depth_17_extension().encode()
                contents = contents.replace(b"</table>", extension + b"</table>")
            if name in ("[Content_Types].xml", _REPORT_RELS):
                contents = contents.replace(b"table1.xml", b"orders.dat")
            if name == "[Content_Types].xml":
                contents = contents.replace(_TABLE_MIME.encode(), b"application/octet-stream", 1)
            after.writestr(name, contents)
    data = output.getvalue()
    exact = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=17))
    lower = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act
    opened = ruxcel.Workbook.open_edit_bytes(data, exact)

    # Assert
    assert opened.worksheet("Report").table("Orders").spec.headers == ["Qty"]

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_edit: XML exceeds nesting depth limit$"):
        ruxcel.Workbook.open_edit_bytes(data, lower)


def test_open_rejects_load_limit_excesses() -> None:
    # Arrange
    package = BytesIO()
    with ZipFile(package, "w") as archive:
        archive.writestr("xl/large.xml", "x" * 128)
    options = ruxcel.OpenOptions(
        load_limits=ruxcel.LoadLimits(max_uncompressed_bytes=64),
    )

    # Act / Assert
    with pytest.raises(OSError, match="open_read: XLSX exceeds uncompressed size limit"):
        ruxcel.Workbook.open_read_bytes(package.getvalue(), options)


@pytest.mark.parametrize("part", ["sales.xml", "sales.XML", "sales.dat"])
def test_worksheet_depth_limit_follows_relationship(part: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Other")
    source.add_worksheet("Sales").write("A1", number=24)
    extension = (
        '<extLst><ext uri="{12345678-ABCD-EF01-2345-6789ABCD1234}" xmlns:q="urn:other">'
        + "<q:x>" * 20
        + "</q:x>" * 20
        + "</ext></extLst>"
    )
    data = replace_zip_part(
        _rename_worksheet_part(source.to_bytes(), target=f"/{part}", part=part),
        part,
        lambda xml: xml.replace("</worksheet>", extension + "</worksheet>"),
    )
    options = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act / Assert
    with pytest.raises(OSError, match="open_read: XML exceeds nesting depth limit"):
        ruxcel.Workbook.open_read_bytes(data, options)
    with pytest.raises(OSError, match="open_edit: XML exceeds nesting depth limit"):
        ruxcel.Workbook.open_edit_bytes(data, options)
    assert ruxcel.Workbook.open_read_bytes(data).worksheet("Sales").cell("A1").number == 24


def _desktop_report() -> ruxcel.Workbook:
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write_matrix(
        "A1",
        [[10], [20]],
        table=ruxcel.TableSpec(
            name="Sales",
            headers=["Amount"],
            style="TableStyleMedium2",
            sort_by=[ruxcel.SortKey("Amount", descending=True)],
        ),
    )
    report.range("A2:A3").set_style(ruxcel.Style(number_format="0.00"))
    report.write("C1", text="Total", style=ruxcel.Style(font=ruxcel.Font(bold=True)))
    report.merge("C1:D1")
    report.write("C2", formula=ruxcel.Formula("=SUM(A2:A3)", 30))
    report.set_column_width("A", 18)
    report.set_row_height(1, 24)
    report.freeze_panes(1, 0)
    workbook.add_worksheet("Summary").write_column("A1", ["Total", 30])
    return workbook


def desktop_pivot(data: bytes) -> bytes:
    package = _with_pivot_package(data, source='name="Sales"', output_sheet=2)
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    relationships = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    cache = (
        f'<pivotCacheDefinition xmlns="{main}" xmlns:r="{relationships}" r:id="rId1" '
        'recordCount="2" refreshedVersion="6" createdVersion="6" minRefreshableVersion="3">'
        '<cacheSource type="worksheet"><worksheetSource name="Sales"/></cacheSource>'
        '<cacheFields count="1"><cacheField name="Amount" numFmtId="0">'
        '<sharedItems containsSemiMixedTypes="0" containsString="0" containsNumber="1" '
        'containsInteger="1" minValue="10" maxValue="20"/>'
        "</cacheField></cacheFields></pivotCacheDefinition>"
    )
    records = (
        f'<pivotCacheRecords xmlns="{main}" count="2">'
        '<r><n v="20"/></r><r><n v="10"/></r></pivotCacheRecords>'
    )
    definition = (
        f'<pivotTableDefinition xmlns="{main}" name="SalesPivot" cacheId="1" '
        'dataCaption="Values" updatedVersion="6" createdVersion="6" minRefreshableVersion="3">'
        '<location ref="A1:A2" firstHeaderRow="1" firstDataRow="1" firstDataCol="0"/>'
        '<pivotFields count="1"><pivotField dataField="1" showAll="0"/></pivotFields>'
        '<rowItems count="1"><i><x/></i></rowItems><colItems count="1"><i><x/></i></colItems>'
        '<dataFields count="1"><dataField name="Total" fld="0" subtotal="sum"/></dataFields>'
        "</pivotTableDefinition>"
    )
    rule = (
        '<conditionalFormatting sqref="A2:A3"><cfRule type="colorScale" priority="1">'
        '<colorScale><cfvo type="num" val="10"/><cfvo type="num" val="40"/>'
        '<color rgb="FFFF0000"/><color rgb="FF00FF00"/></colorScale>'
        "</cfRule></conditionalFormatting>"
    )
    sort = '<sortState ref="A2:A3"><sortCondition ref="A2:A3" descending="1"/></sortState>'
    package = replace_zip_part(package, "xl/pivotCache/pivotCacheDefinition1.xml", lambda _: cache)
    package = replace_zip_part(package, "xl/pivotCache/pivotCacheRecords1.xml", lambda _: records)
    package = replace_zip_part(package, "xl/pivotTables/pivotTable1.xml", lambda _: definition)
    package = replace_zip_part(
        package, "xl/worksheets/sheet2.xml", lambda xml: xml.replace(_PIVOT_PARTS, "")
    )
    package = replace_zip_part(
        package,
        "xl/tables/table1.xml",
        lambda xml: xml.replace(
            '<autoFilter ref="A1:A3"/>', f'<autoFilter ref="A1:A3">{sort}</autoFilter>'
        ),
    )
    return replace_sheet_xml(
        package, lambda xml: xml.replace("</mergeCells>", f"</mergeCells>{rule}")
    )


def assert_desktop_bindings(
    archive: ZipFile,
    sheets: tuple[str, ...],
    *,
    tables: int,
    pivot: bool = False,
    table_sheets: tuple[int, ...] | None = None,
) -> None:
    workbook, _ = _assert_recalculation(archive)
    namespace = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    key = f"{{{namespace}}}id"

    def link(part: str, kind: str, target: str) -> str:
        root = ElementTree.fromstring(archive.read(part))
        (relation,) = root.findall(
            f"{{*}}Relationship[@Type='{namespace}/{kind}'][@Target='{target}']"
        )
        assert relation.get("TargetMode", "Internal") == "Internal"
        return relation.attrib["Id"]

    types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    expected = {
        "/xl/workbook.xml": "sheet.main",
        "/xl/worksheets/sheet1.xml": "worksheet",
        "/xl/worksheets/sheet2.xml": "worksheet",
        "/xl/styles.xml": "styles",
        "/xl/sharedStrings.xml": "sharedStrings",
    }
    for index in range(1, tables + 1):
        expected[f"/xl/tables/table{index}.xml"] = "table"
    if pivot:
        expected["/xl/pivotTables/pivotTable1.xml"] = "pivotTable"
        expected["/xl/pivotCache/pivotCacheDefinition1.xml"] = "pivotCacheDefinition"
        expected["/xl/pivotCache/pivotCacheRecords1.xml"] = "pivotCacheRecords"
    for name, kind in expected.items():
        (override,) = types.findall(f"{{*}}Override[@PartName='{name}']")
        assert override.get("ContentType") == f"{mime}{kind}+xml"

    link("_rels/.rels", "officeDocument", "xl/workbook.xml")
    rels = "xl/_rels/workbook.xml.rels"
    link(rels, "styles", "styles.xml")
    link(rels, "sharedStrings", "sharedStrings.xml")
    if table_sheets is None:
        table_sheets = tuple(range(1, tables + 1))
    assert len(table_sheets) == tables
    for idx, name in enumerate(sheets, 1):
        (tab,) = workbook.findall(f"{{*}}sheets/{{*}}sheet[@name='{name}']")
        assert tab.get(key) == link(rels, "worksheet", f"worksheets/sheet{idx}.xml")
        if idx in table_sheets:
            table_id = table_sheets.index(idx) + 1
            sheet = ElementTree.fromstring(archive.read(f"xl/worksheets/sheet{idx}.xml"))
            (table,) = sheet.findall("{*}tableParts/{*}tablePart")
            assert table.get(key) == link(
                f"xl/worksheets/_rels/sheet{idx}.xml.rels",
                "table",
                f"../tables/table{table_id}.xml",
            )
    if pivot:
        (entry,) = workbook.findall("{*}pivotCaches/{*}pivotCache[@cacheId='1']")
        cache = "pivotCache/pivotCacheDefinition1.xml"
        assert entry.get(key) == link(rels, "pivotCacheDefinition", cache)
        link(_PIVOT_RELATIONSHIPS, "pivotTable", "../pivotTables/pivotTable1.xml")
        link(_PIVOT_CACHE_LINK, "pivotCacheDefinition", "../" + cache)
        definition = ElementTree.fromstring(archive.read("xl/" + cache))
        assert definition.get(key) == link(
            _PIVOT_RECORDS_LINK, "pivotCacheRecords", "pivotCacheRecords1.xml"
        )


def _assert_desktop_pivot(archive: ZipFile, report: ElementTree.Element) -> None:
    cache = ElementTree.fromstring(archive.read("xl/pivotCache/pivotCacheDefinition1.xml"))
    records = ElementTree.fromstring(archive.read("xl/pivotCache/pivotCacheRecords1.xml"))
    pivot = ElementTree.fromstring(archive.read("xl/pivotTables/pivotTable1.xml"))
    assert cache.get("refreshOnLoad") == "1"
    assert cache.find("{*}cacheSource/{*}worksheetSource[@name='Sales']") is not None
    assert cache.find("{*}cacheFields/{*}cacheField[@name='Amount']") is not None
    assert cache.get("recordCount") == records.get("count") == "2"
    assert [n.attrib["v"] for n in records.findall("{*}r/{*}n")] == ["20", "10"]
    assert pivot.get("cacheId") == "1"
    assert pivot.find("{*}location[@ref='A1:A2']") is not None
    (field,) = pivot.findall("{*}dataFields/{*}dataField")
    assert (field.get("name"), field.get("fld"), field.get("subtotal")) == ("Total", "0", "sum")
    (rule,) = report.findall("{*}conditionalFormatting[@sqref='A2:A3']/{*}cfRule")
    assert (rule.get("type"), rule.get("priority")) == ("colorScale", "1")
    scale = rule.find("{*}colorScale")
    assert scale is not None
    assert [(v.get("type"), v.get("val")) for v in scale.findall("{*}cfvo")] == [
        ("num", "10"),
        ("num", "40"),
    ]
    assert [c.get("rgb") for c in scale.findall("{*}color")] == ["FFFF0000", "FF00FF00"]


@pytest.mark.parametrize(
    ("mode", "amount"), [("created", 20), ("noop", 20), ("edited", 40), ("rendered", 50)]
)
def test_desktop_sales_report(tmp_path: Path, mode: str, amount: int) -> None:
    # Arrange
    workbook = _desktop_report()
    if mode != "created":
        workbook = ruxcel.Workbook.open_edit_bytes(desktop_pivot(workbook.to_bytes()))
    path = tmp_path / f"{mode}.xlsx"

    # Act
    if mode == "edited":
        workbook.worksheet("Report").write("A2", number=amount)
    elif mode == "rendered":
        workbook.worksheet("Report").write("A2", text="{{ root.amount }}")
        template = ruxcel.Workbook.open_template_bytes(workbook.to_bytes())
        workbook = template.render({"amount": amount})
    workbook.save(path)
    repeated = workbook.to_bytes()

    # Assert
    for data in path.read_bytes(), repeated:
        restored = ruxcel.Workbook.open_read_bytes(data)
        report = restored.worksheet("Report")
        assert report.table("Sales").spec.range == "A1:A3"
        assert _number_and_format(report.cell("A2")) == (amount, "0.00")
        assert _number_and_format(report.cell("A3")) == (10, "0.00")
        assert report.cell("C2").formula.expression == "=SUM(A2:A3)"
        assert report.cell("C2").formula.cached_value == 30
        assert _cell_font(report.cell("C1")).bold is True
        assert report.frozen_panes() == (1, 0)
        assert report.row_height(1) == 24
        assert restored.worksheet("Summary").cell("A2").number == 30
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            assert_desktop_bindings(
                archive, ("Report", "Summary"), tables=1, pivot=mode != "created"
            )
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            assert sheet.find("{*}mergeCells/{*}mergeCell[@ref='C1:D1']") is not None
            (column,) = sheet.findall("{*}cols/{*}col[@min='1'][@max='1']")
            assert 18 <= float(column.attrib["width"]) < 19
            assert_formula_xml(sheet, "C2", "SUM(A2:A3)", "n", "30")
            table = ElementTree.fromstring(archive.read("xl/tables/table1.xml"))
            assert table.get("displayName") == "Sales"
            assert table.get("ref") == "A1:A3"
            assert table.find("{*}tableStyleInfo[@name='TableStyleMedium2']") is not None
            if mode != "created":
                _assert_desktop_pivot(archive, sheet)
                (sort,) = table.findall("{*}autoFilter/{*}sortState[@ref='A2:A3']/{*}sortCondition")
                assert (sort.get("ref"), sort.get("descending")) == ("A2:A3", "1")


@pytest.mark.parametrize("mode", ["created", "edited", "rendered"])
def test_excel_acceptance_totals(tmp_path: Path, mode: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write_matrix("A1", [["Amount"], ["{{ root.amount }}" if mode == "rendered" else 5]])
    report.add_table("A1:A2", ruxcel.TableSpec(header_first_row=True, name="Sales"))
    totals = {
        "Amount": "sum",
        "@Amount": "sum",
        "Average": "average",
        "Count": "count",
        "Min": "min",
        "Max": "max",
        "FILTER(X)": "sum",
        "A\rB": "sum",
        "A_x000D_B": "sum",
    }
    rows = [[10, 100, 2, 4, 9, 5, 6, 8, 10], [20, 300, 8, 3, 3, 12, 7, 9, 9]]
    workbook.add_worksheet("Fields").write_matrix("A1", [list(totals), *rows])
    if mode == "edited":
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    elif mode == "rendered":
        workbook = ruxcel.Workbook.open_template_bytes(workbook.to_bytes()).render({"amount": 5})
    sales = workbook.worksheet("Report").table("Sales")
    spec = sales.spec
    spec.totals = {"Amount": "sum"}
    path = tmp_path / f"totals-{mode}.xlsx"

    # Act
    sales.apply_spec(spec)
    workbook.worksheet("Fields").add_table(
        "A1:I3", ruxcel.TableSpec(header_first_row=True, name="Metrics", totals=totals)
    )
    workbook.save(path)
    repeated = workbook.to_bytes()

    # Assert
    expected = [
        "SUBTOTAL(109,[Amount])",
        "SUBTOTAL(109,['@Amount])",
        "SUBTOTAL(101,[Average])",
        "SUBTOTAL(103,[Count])",
        "SUBTOTAL(105,[Min])",
        "SUBTOTAL(104,[Max])",
        "SUBTOTAL(109,G2:G3)",
        "SUBTOTAL(109,H2:H3)",
        "SUBTOTAL(109,[A_x000D_B])",
    ]
    for data in path.read_bytes(), repeated:
        restored = ruxcel.Workbook.open_read_bytes(data)
        single = restored.worksheet("Report")
        assert single.cell("A2").number == 5
        assert single.table("Sales").spec.range == "A1:A3"
        assert single.cell("A3").formula.expression == "=SUBTOTAL(109,[Amount])"
        fields = restored.worksheet("Fields")
        assert fields.table("Metrics").spec.totals == totals
        assert [fields.cell(f"{col}1").value for col in "ABCDEFGHI"] == list(totals)
        for row, values in enumerate(rows, 2):
            assert [fields.cell(f"{col}{row}").number for col in "ABCDEFGHI"] == values
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            assert_desktop_bindings(archive, ("Report", "Fields"), tables=2)
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            assert_formula_xml(sheet, "A3", expected[0], "n", None)
            metrics = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
            assert sheet.find("{*}dimension[@ref='A1:A3']") is not None
            assert metrics.find("{*}dimension[@ref='A1:I4']") is not None
            assert metrics.find(".//{*}f[@t='array']") is None
            for col, expression in zip("ABCDEFGHI", expected, strict=True):
                assert fields.cell(f"{col}4").formula.expression == f"={expression}"
                assert_formula_xml(metrics, f"{col}4", expression, "n", None)
            for index, ref, filtered in [(1, "A1:A3", "A1:A2"), (2, "A1:I4", "A1:I3")]:
                table = ElementTree.fromstring(archive.read(f"xl/tables/table{index}.xml"))
                assert table.get("ref") == ref
                assert table.get("totalsRowCount") == table.get("totalsRowShown") == "1"
                assert table.find(f"{{*}}autoFilter[@ref='{filtered}']") is not None


def _desktop_insertion_source(*, merged: bool) -> bytes:
    workbook = ruxcel.Workbook.new()
    data = workbook.add_worksheet("Sales Data")
    data.write("B1", text="Amount")
    data.write_column("B3", [10, 20, 30])
    data.write("C3", text="Group")
    if merged:
        data.merge("C3:C5")
    data.write("D3", link=ruxcel.Link("https://example.com", "Details"))
    data.write_column("D4", ["Details", "Details"])
    data.write("B7", text="End")
    data.freeze_panes(5, 1)
    summary = workbook.add_worksheet("Summary")
    summary.write("A1", formula=ruxcel.Formula("=SUM('Sales Data'!$B$3:$B$5)", 60))
    summary.write(
        "A2", formula=ruxcel.Formula("='Sales Data'!B3+'Sales Data'!$B4+'Sales Data'!B$5", 60)
    )
    return replace_sheet_xml(
        workbook.to_bytes(),
        lambda xml: xml.replace('<hyperlink ref="D3"', '<hyperlink ref="D3:D5"'),
    )


@pytest.mark.parametrize(
    ("row", "references", "value_rows", "merge", "link", "top_left"),
    [
        (1, "$B$4:$B$6", (4, 5, 6), "C4:C6", "D4:D6", "B7"),
        (4, "$B$3:$B$6", (3, 5, 6), None, "D3:D6", "B7"),
        (7, "$B$3:$B$5", (3, 4, 5), "C3:C5", "D3:D5", "B6"),
    ],
    ids=["before", "inside-without-merge", "after"],
)
def test_desktop_insert_rows(
    tmp_path: Path,
    row: int,
    references: str,
    value_rows: tuple[int, int, int],
    merge: str | None,
    link: str,
    top_left: str,
) -> None:
    # Arrange
    source = _desktop_insertion_source(merged=row != 4)
    path = tmp_path / f"before-insert-{row}.xlsx"
    path.write_bytes(source)
    workbook = ruxcel.Workbook.open_edit(path)
    report = workbook.worksheet("Sales Data")
    expected = f"=SUM('Sales Data'!{references})"
    first, middle, last = value_rows
    mixed = f"='Sales Data'!B{first}+'Sales Data'!$B{middle}+'Sales Data'!B${last}"
    destination = tmp_path / f"after-insert-{row}.xlsx"

    # Act
    report.insert_rows(row)
    workbook.save(destination)
    repeated = workbook.to_bytes()

    # Assert
    assert _link_xml(source) == {"D3:D5": ("https://example.com", None)}
    original_sales = ruxcel.Workbook.open_read_bytes(source).worksheet("Sales Data")
    assert original_sales.cell("B7").value == "End"
    with ZipFile(BytesIO(source)) as archive:
        assert_desktop_bindings(archive, ("Sales Data", "Summary"), tables=0)
        original = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert original.find(".//{*}pane[@topLeftCell='B6']") is not None
    assert (original.find("{*}mergeCells/{*}mergeCell[@ref='C3:C5']") is not None) == (row != 4)
    for data in destination.read_bytes(), repeated:
        assert _link_xml(data) == {link: ("https://example.com", None)}
        restored = ruxcel.Workbook.open_read_bytes(data)
        sales = restored.worksheet("Sales Data")
        assert sales.cell(f"B{row}").type is ruxcel.CellType.EMPTY
        assert sales.cell("B8").value == "End"
        assert [sales.cell(f"B{n}").number for n in value_rows] == [10, 20, 30]
        assert restored.worksheet("Summary").cell("A1").formula.expression == expected
        assert restored.worksheet("Summary").cell("A2").formula.expression == mixed
        with ZipFile(BytesIO(data)) as archive:
            assert_desktop_bindings(archive, ("Sales Data", "Summary"), tables=0)
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            summary = ElementTree.fromstring(archive.read("xl/worksheets/sheet2.xml"))
        dimension = "B2:D8" if row == 1 else "B1:D8"
        assert sheet.find(f"{{*}}dimension[@ref='{dimension}']") is not None
        assert summary.findtext(".//{*}c[@r='A1']/{*}f") == expected[1:]
        assert summary.findtext(".//{*}c[@r='A2']/{*}f") == mixed[1:]
        (pane,) = sheet.findall(".//{*}pane[@state='frozen']")
        assert pane.get("topLeftCell") == top_left
        merges = sheet.findall("{*}mergeCells/{*}mergeCell")
        assert [item.attrib["ref"] for item in merges] == ([merge] if merge else [])


def test_workbook_packages_have_consistent_relationships() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", text="source")

    # Act
    created = source.to_bytes()
    no_op = ruxcel.Workbook.open_edit_bytes(created).to_bytes()
    edited = ruxcel.Workbook.open_edit_bytes(no_op)
    edited.worksheet("Report").write("A1", text="edited")
    edited_once = edited.to_bytes()
    edited_twice = ruxcel.Workbook.open_edit_bytes(edited_once).to_bytes()

    # Assert
    assert_package_relationships(created)
    assert_package_relationships(no_op)
    assert_package_relationships(edited_once)
    assert_package_relationships(edited_twice)


def _without_styles_part(*, orphan: bool = False) -> bytes:
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("B2", number=24)
    return _unlink_styles(workbook.to_bytes(), keep_part=orphan)


def _unlink_styles(data: bytes, *, keep_part: bool) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as result:
        for name in source.namelist():
            if not keep_part and name == "xl/styles.xml":
                continue
            content = source.read(name)
            if name in ("xl/_rels/workbook.xml.rels", "[Content_Types].xml"):
                root = ElementTree.fromstring(content)
                for child in list(root):
                    if child.get("Target") == "styles.xml" or (
                        not keep_part and child.get("PartName") == "/xl/styles.xml"
                    ):
                        root.remove(child)
                content = b"\xef\xbb\xbf" + ElementTree.tostring(root)
            result.writestr(name, content)
    return output.getvalue()


def _set_style_indices(data: bytes, index: str | None) -> bytes:
    def set_style_indices(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        for cell in root.findall(".//{*}c"):
            if index is not None:
                cell.set("s", index)
            else:
                cell.attrib.pop("s", None)
        return ElementTree.tostring(root, encoding="unicode")

    return replace_sheet_xml(data, set_style_indices)


@pytest.mark.parametrize("stale_index", [False, True])
def test_workbook_without_styles_part(stale_index: bool) -> None:
    # Arrange
    data = _set_style_indices(_without_styles_part(), "1" if stale_index else None)
    config = ruxcel.BatchConfig(start_row=2, start_column="B", end_column="B")

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data)
    with ruxcel.scan_batches(data, sheet="Sales", config=config) as batches:
        streamed = next(batches).rows[0][0]
    edited = ruxcel.Workbook.open_edit_bytes(data)
    rendered = ruxcel.Workbook.open_template_bytes(data).render({})
    unchanged = edited.to_bytes()
    template = rendered.to_bytes()
    edited.worksheet("Sales").write("D4", number=25)
    updated = edited.to_bytes()

    # Assert
    for book in opened, edited, rendered:
        cell = book.worksheet("Sales").cell("B2")
        assert cell.number == streamed.number == 24
        assert cell.style.number_format == "General"
        assert cell.style.font is not None
        assert cell.style.font.bold is False
    assert ruxcel.Workbook.open_read_bytes(updated).worksheet("Sales").cell("D4").number == 25
    for package in unchanged, template, updated:
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            assert "xl/styles.xml" not in archive.namelist()
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            assert sheet.find(".//{*}c[@s]") is None
        assert ruxcel.Workbook.open_read_bytes(package).worksheet("Sales").cell("B2").number == 24


@pytest.mark.parametrize("orphan", [False, True])
def test_add_first_direct_style_without_styles_part(orphan: bool) -> None:
    # Arrange
    data = _without_styles_part(orphan=orphan)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    style = ruxcel.Style(number_format="0.000", font=ruxcel.Font(bold=True))

    # Act
    edited.worksheet("Sales").write("C3", number=12, style=style)
    edited.add_worksheet("Extra")
    saved = edited.to_bytes()
    reedited = ruxcel.Workbook.open_edit_bytes(saved).to_bytes()

    # Assert
    for package in saved, reedited:
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            path = _assert_styles_part(archive)
            if orphan:
                with ZipFile(BytesIO(data)) as original:
                    assert archive.read("xl/styles.xml") == original.read("xl/styles.xml")
                assert path != "xl/styles.xml"
            for name in "xl/_rels/workbook.xml.rels", "[Content_Types].xml":
                assert archive.read(name).startswith(b"\xef\xbb\xbf")
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            styles = ElementTree.fromstring(archive.read(path))
            (cell,) = sheet.findall(".//{*}c[@r='C3']")
            xf = styles.findall("{*}cellXfs/{*}xf")[int(cell.attrib["s"])]
            font = styles.findall("{*}fonts/{*}font")[int(xf.attrib["fontId"])]
            assert font.find("{*}b") is not None
            format_id = xf.attrib["numFmtId"]
            (number,) = styles.findall(f"{{*}}numFmts/{{*}}numFmt[@numFmtId='{format_id}']")
            assert number.get("formatCode") == "0.000"
        restored = ruxcel.Workbook.open_read_bytes(package).worksheet("Sales")
        assert restored.cell("B2").number == 24
        assert restored.cell("B2").style.number_format == "General"
        assert restored.cell("C3").number == 12
        assert restored.cell("C3").style.number_format == "0.000"


def _minimal_styles_part(contents: str, index: str | None = None) -> bytes:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Sales")
    sheet.write("B2", number=24)
    sheet.write("C2", number=13)
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    original = f'\ufeff<styleSheet xmlns="{ns}" xmlns:x="urn:custom" x:keep="yes"{contents}'
    plain = _set_style_indices(workbook.to_bytes(), index)
    return replace_zip_part(plain, "xl/styles.xml", lambda _: original)


def test_scan_batches_reads_styles_part_index_with_whitespace() -> None:
    # Arrange
    data = _minimal_styles_part(
        '><cellXfs count="1"><xf numFmtId="14"/></cellXfs></styleSheet>', index=" 0 "
    )
    config = ruxcel.BatchConfig(start_row=2, start_column="C", end_column="C")

    # Act
    cell = ruxcel.Workbook.open_read_bytes(data).worksheet("Sales").cell("C2")
    with ruxcel.scan_batches(data, sheet="Sales", config=config) as batches:
        streamed = next(batches).rows[0][0]

    # Assert
    assert cell.type is streamed.type is ruxcel.CellType.DATE
    assert cell.date == streamed.date == date(1900, 1, 13)


@pytest.mark.parametrize("stale_index", [False, True])
@pytest.mark.parametrize(
    "contents",
    [
        "/>",
        "></styleSheet>",
        '><fonts/><fills count="0"/><borders></borders><cellXfs count="0"/></styleSheet>',
        (
            '><numFmts count="0"/><cellXfs count="1"><xf numFmtId="0" applyNumberFormat="0"/>'
            '</cellXfs><dxfs count="1"><dxf><font><i/></font></dxf></dxfs></styleSheet>'
        ),
    ],
    ids=["self-closing", "paired", "empty-sections", "partial"],
)
def test_add_first_direct_style_to_minimal_styles_part(contents: str, stale_index: bool) -> None:
    # Arrange
    ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    data = _minimal_styles_part(contents, "1" if stale_index else None)
    edited = ruxcel.Workbook.open_edit_bytes(data)
    style = ruxcel.Style(number_format="0.0000", font=ruxcel.Font(bold=True))

    # Act
    edited.worksheet("Sales").cell("B2").set_style(style)
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Sales")

    # Assert
    assert _number_and_format(restored.cell("B2")) == (24, "0.0000")
    assert _number_and_format(restored.cell("C2")) == (13, "General")
    assert_package_relationships(saved)
    with ZipFile(BytesIO(saved)) as archive:
        assert _assert_styles_part(archive) == "xl/styles.xml"
        assert archive.read("xl/styles.xml").startswith(b"\xef\xbb\xbf")
    styles, xf = _xml_direct_style(saved, "B2")
    assert styles.get("{urn:custom}keep") == "yes"
    order = ["numFmts", "fonts", "fills", "borders", "cellXfs"]
    if "dxfs" in contents:
        order.append("dxfs")
        assert styles.find("{*}dxfs/{*}dxf/{*}font/{*}i") is not None
        assert styles.findall("{*}cellXfs/{*}xf")[0].get("applyNumberFormat") == "0"
    assert [element.tag for element in styles] == [f"{{{ns}}}{name}" for name in order]
    for section in styles:
        assert section.get("count") == str(len(section))
    default = styles.findall("{*}cellXfs/{*}xf")[0]
    assert default.get("numFmtId", "0") == "0"
    assert default.get("fontId", "0") == "0"
    fonts = styles.findall("{*}fonts/{*}font")
    assert fonts[0].find("{*}b") is None
    assert fonts[int(xf.attrib["fontId"])].find("{*}b") is not None


@pytest.mark.parametrize(
    ("font", "fill", "border"),
    [
        (
            "<b/>",
            '<patternFill patternType="solid"><fgColor rgb="FFFF0000"/></patternFill>',
            '<left style="thin"/>',
        ),
        (
            '<vertAlign val="superscript"/>',
            (
                '<gradientFill><stop position="0"><color rgb="FFFF0000"/></stop>'
                '<stop position="1"><color rgb="FF00FF00"/></stop></gradientFill>'
            ),
            '<vertical style="thin"/>',
        ),
    ],
    ids=["direct", "other-properties"],
)
def test_minimal_styles_part_keeps_unused_components_out_of_default_style(
    font: str, fill: str, border: str
) -> None:
    # Arrange
    data = _minimal_styles_part(
        f'><fonts count="1"><font>{font}</font></fonts>'
        f'<fills count="1"><fill>{fill}</fill></fills>'
        f'<borders count="1"><border>{border}</border></borders></styleSheet>'
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    edited.worksheet("Sales").cell("B2").set_style(ruxcel.Style(number_format="0.0000"))
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Sales")

    # Assert
    assert _number_and_format(restored.cell("B2")) == (24, "0.0000")
    assert _number_and_format(restored.cell("C2")) == (13, "General")
    for address in "B2", "C2":
        style = restored.cell(address).style
        assert style.font is not None
        assert style.font.bold is False
        assert style.fill is not None
        assert style.fill.pattern is None
        assert style.fill.color is None
        assert style.border is not None
        assert style.border.left is not None
        assert style.border.left.style is None
    styles, xf = _xml_direct_style(saved, "B2")
    with ZipFile(BytesIO(saved)) as archive:
        xml = archive.read("xl/styles.xml").decode()
    assert f"<font>{font}</font>" in xml
    assert f"<fill>{fill}</fill>" in xml
    assert f"<border>{border}</border>" in xml
    default = styles.findall("{*}cellXfs/{*}xf")[0]
    for field in "fontId", "fillId", "borderId":
        assert default.attrib[field] != "0"
        assert xf.attrib[field] != "0"


@pytest.mark.parametrize(
    ("field", "index"),
    [("numFmtId", 164), ("fontId", 1), ("fillId", 1), ("fillId", 2), ("borderId", 1)],
)
def test_minimal_styles_part_reserves_unbound_xf_references(field: str, index: int) -> None:
    # Arrange
    data = _minimal_styles_part(
        f'><cellXfs count="1"><xf {field}="{index}"/></cellXfs></styleSheet>', index="0"
    )
    edited = ruxcel.Workbook.open_edit_bytes(data)
    style = ruxcel.Style(
        number_format="yyyy-mm-dd",
        font=ruxcel.Font(bold=True),
        fill=ruxcel.Fill(color=ruxcel.Color.hex("#FF0000")),
        border=ruxcel.Border(left=ruxcel.BorderSide(style="thin")),
    )

    # Act
    edited.worksheet("Sales").cell("B2").set_style(style)
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Sales")

    # Assert
    neighbor = restored.cell("C2")
    assert _number_and_format(neighbor) == (13, "General")
    assert neighbor.style.font is not None
    assert neighbor.style.font.bold is False
    assert neighbor.style.fill is not None
    assert neighbor.style.fill.pattern is None
    assert neighbor.style.border is not None
    assert neighbor.style.border.left is not None
    assert neighbor.style.border.left.style is None
    assert restored.cell("B2").style.number_format == "yyyy-mm-dd"
    styles, original = _xml_direct_style(saved, "C2")
    assert original is styles.findall("{*}cellXfs/{*}xf")[0]
    assert original.attrib == {field: str(index)}
    _, xf = _xml_direct_style(saved, "B2")
    assert xf.attrib[field] != str(index)
    font, fill, border = _xml_style_parts(saved, "B2")
    assert font.find("{*}b") is not None
    assert fill.find("{*}patternFill/{*}fgColor[@rgb='FFFF0000']") is not None
    assert border.find("{*}left[@style='thin']") is not None


@pytest.mark.parametrize(
    ("index", "cell_index"),
    [("0", " 0 "), ("1", None), ("1", " 1 ")],
    ids=["valid", "stale-row-column", "stale-cell"],
)
def test_minimal_styles_part_preserves_only_bound_worksheet_styles(
    index: str, cell_index: str | None
) -> None:
    # Arrange
    data = _minimal_styles_part('><cellXfs count="1"><xf numFmtId="2"/></cellXfs></styleSheet>')

    def set_style_references(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        ns = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        (rows,) = root.findall("{*}sheetData")
        columns = ElementTree.Element(f"{ns}cols")
        ElementTree.SubElement(columns, f"{ns}col", min="3", max="3", width="12", style=index)
        root.insert(list(root).index(rows), columns)
        (row,) = rows.findall("{*}row")
        row.set("s", index)
        row.set("customFormat", "1")
        (cell,) = row.findall("{*}c[@r='C2']")
        if cell_index is not None:
            cell.set("s", cell_index)
        return ElementTree.tostring(root, encoding="unicode")

    edited = ruxcel.Workbook.open_edit_bytes(replace_sheet_xml(data, set_style_references))

    # Act
    edited.worksheet("Sales").cell("B2").set_style(ruxcel.Style(number_format="0.0000"))
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Sales")

    # Assert
    assert _number_and_format(restored.cell("B2")) == (24, "0.0000")
    assert _number_and_format(restored.cell("C2")) == (13, "0.00" if index == "0" else "General")
    with ZipFile(BytesIO(saved)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    (row,) = sheet.findall("{*}sheetData/{*}row")
    (cell,) = row.findall("{*}c[@r='C2']")
    (column,) = sheet.findall("{*}cols/{*}col")
    assert column.get("width") == "12"
    if index == "0":
        assert row.get("s") == column.get("style") == cell.attrib["s"].strip() == "0"
        assert row.get("customFormat") == "1"
    else:
        assert row.get("s") is None
        assert row.get("customFormat") is None
        assert column.get("style") is None
        assert cell.get("s") is None


def _assert_styles_part(archive: ZipFile) -> str:
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"
    rels = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    rel_ns = "{http://schemas.openxmlformats.org/package/2006/relationships}"
    (relationship,) = rels.findall(f"{rel_ns}Relationship[@Type='{rel}']")
    path = normpath(join("xl", relationship.attrib["Target"])).lstrip("/")
    assert archive.namelist().count(path) == 1
    types = ElementTree.fromstring(archive.read("[Content_Types].xml"))
    ns = "{http://schemas.openxmlformats.org/package/2006/content-types}"
    (override,) = types.findall(f"{ns}Override[@PartName='/{path}']")
    assert override.get("ContentType") == (
        "application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"
    )
    return path


def _rename_styles_part(data: bytes, path: str) -> bytes:
    output = BytesIO()
    with ZipFile(BytesIO(data)) as source, ZipFile(output, "w") as result:
        for name in source.namelist():
            content = source.read(name)
            if name == "xl/styles.xml":
                name = path
            elif name == "[Content_Types].xml":
                content = content.replace(b"/xl/styles.xml", f"/{path}".encode())
            elif name == "xl/_rels/workbook.xml.rels":
                content = content.replace(b'Target="styles.xml"', f'Target="/{path}"'.encode())
            result.writestr(name, content)
    return output.getvalue()


@pytest.mark.parametrize("part", ["xl/styles.xml", "xl/styles.XML", "xl/fmt.dat"])
def test_styles_part_depth_limit_follows_relationship(part: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("B2", number=24)
    extension = (
        '<extLst><ext uri="urn:custom"><a xmlns="urn:custom">'
        + "<c>" * 16
        + "</c>" * 16
        + "</a></ext></extLst>"
    )
    data = replace_zip_part(
        _rename_styles_part(workbook.to_bytes(), part),
        part,
        lambda xml: xml.replace("</styleSheet>", extension + "</styleSheet>"),
    )
    options = ruxcel.OpenOptions(load_limits=ruxcel.LoadLimits(max_xml_depth=16))

    # Act / Assert
    with pytest.raises(OSError, match="open_read: XML exceeds nesting depth limit"):
        ruxcel.Workbook.open_read_bytes(data, options)
    with pytest.raises(OSError, match="open_edit: XML exceeds nesting depth limit"):
        ruxcel.Workbook.open_edit_bytes(data, options)
    with pytest.raises(OSError, match="open_template: XML exceeds nesting depth limit"):
        ruxcel.Workbook.open_template_bytes(data, options)
    assert ruxcel.Workbook.open_read_bytes(data).worksheet("Sales").cell("B2").number == 24


def test_styles_part_follows_workbook_relationship() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    day = date(2026, 9, 7)
    workbook.add_worksheet("Sales").write("A1", date=day)
    path = "xl/looks/formats.xml"
    data = _rename_styles_part(workbook.to_bytes(), path)
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Sales").cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    saved = edited.to_bytes()

    # Assert
    for package, bold in (data, False), (saved, True):
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            assert _assert_styles_part(archive) == path
            assert "xl/styles.xml" not in archive.namelist()
        cell = ruxcel.Workbook.open_read_bytes(package).worksheet("Sales").cell("A1")
        assert cell.date == day
        assert cell.style.font is not None
        assert cell.style.font.bold is bold
        with ruxcel.scan_batches(package, sheet="Sales", config=config) as batches:
            assert next(batches).rows[0][0].date == day


def test_ignore_unlinked_styles_part() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", date=date(1900, 1, 24))
    data = _unlink_styles(workbook.to_bytes(), keep_part=True)
    config = ruxcel.BatchConfig(end_column="A")

    # Act
    opened = ruxcel.Workbook.open_read_bytes(data)
    with ruxcel.scan_batches(data, sheet="Sales", config=config) as batches:
        streamed = next(batches).rows[0][0]

    # Assert
    assert opened.worksheet("Sales").cell("A1").number == streamed.number == 24


@pytest.mark.parametrize(
    "target",
    [
        'Target="missing.xml"',
        'Target="worksheets/sheet1.xml"',
        'Target="styles.xml" TargetMode="External"',
        (
            'Target="styles.xml"/><Relationship Id="extra" Target="styles.xml" '
            'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles"'
        ),
    ],
    ids=["dangling", "wrong-part", "external", "duplicate"],
)
def test_reject_invalid_styles_part_relationship(target: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", number=24)
    data = replace_zip_part(
        workbook.to_bytes(),
        "xl/_rels/workbook.xml.rels",
        lambda xml: xml.replace('Target="styles.xml"', target),
    )

    # Act / Assert
    _assert_invalid_styles_package(data, "styles")


@pytest.mark.parametrize("attribute", ["Id", "Type"])
@pytest.mark.parametrize("value", [None, "", " "], ids=["missing", "empty", "space"])
def test_styles_part_requires_relationship_attributes(attribute: str, value: str | None) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", date=date(2026, 9, 7))

    def damage_relationship(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        (relationship,) = root.findall("{*}Relationship[@Target='styles.xml']")
        if value is None:
            relationship.attrib.pop(attribute)
        else:
            relationship.set(attribute, value)
        return ElementTree.tostring(root, encoding="unicode")

    data = replace_zip_part(workbook.to_bytes(), "xl/_rels/workbook.xml.rels", damage_relationship)

    # Act / Assert
    _assert_invalid_styles_package(data, f"relationship {attribute}")


@pytest.mark.parametrize("override", [False, True], ids=["default", "override"])
def test_styles_part_accepts_effective_content_type(override: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    day = date(2026, 9, 7)
    workbook.add_worksheet("Sales").write("A1", date=day)
    path = "xl/custom.fmt"

    def declare_type(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        (item,) = root.findall(f"{{*}}Override[@PartName='/{path}']")
        mime = item.attrib["ContentType"]
        if not override:
            root.remove(item)
        ElementTree.SubElement(
            root,
            "{http://schemas.openxmlformats.org/package/2006/content-types}Default",
            Extension="FMT",
            ContentType="application/xml" if override else mime,
        )
        return "\ufeff" + ElementTree.tostring(root, encoding="unicode", short_empty_elements=False)

    original = _rename_styles_part(workbook.to_bytes(), path)
    data = replace_zip_part(original, "[Content_Types].xml", declare_type)

    # Act
    edited = ruxcel.Workbook.open_edit_bytes(data)
    edited.worksheet("Sales").cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Sales").cell("A1")

    # Assert
    assert restored.date == day
    assert restored.style.font is not None
    assert restored.style.font.bold is True
    with ZipFile(BytesIO(saved)) as archive, ZipFile(BytesIO(data)) as original_archive:
        assert archive.read("[Content_Types].xml") == original_archive.read("[Content_Types].xml")


@pytest.mark.parametrize("damage", ["default", "override", "duplicate-default", "relative"])
def test_styles_part_rejects_wrong_content_type(damage: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", number=24)

    def damage_type(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        (item,) = root.findall("{*}Override[@PartName='/xl/styles.xml']")
        (default,) = root.findall("{*}Default[@Extension='xml']")
        if damage == "override":
            default.set("ContentType", item.attrib["ContentType"])
            item.set("ContentType", item.attrib["ContentType"].replace("styles", "worksheet"))
        elif damage == "relative":
            item.set("PartName", "xl/styles.xml")
        else:
            root.remove(item)
            if damage == "duplicate-default":
                ElementTree.SubElement(
                    root, default.tag, Extension="XML", ContentType=item.attrib["ContentType"]
                )
        return ElementTree.tostring(root, encoding="unicode")

    data = replace_zip_part(workbook.to_bytes(), "[Content_Types].xml", damage_type)

    # Act / Assert
    _assert_invalid_styles_package(data, "styles content type")


def test_workbook_without_styles_part_rejects_duplicate_default() -> None:
    # Arrange
    def duplicate_default(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        (default,) = root.findall("{*}Default[@Extension='xml']")
        ElementTree.SubElement(root, default.tag, Extension="XML", ContentType="application/xml")
        return ElementTree.tostring(root, encoding="unicode")

    data = replace_zip_part(_without_styles_part(), "[Content_Types].xml", duplicate_default)

    # Act / Assert
    _assert_invalid_styles_package(data, "duplicate styles content type default")


@pytest.mark.parametrize("moved", [False, True], ids=["removed", "renamed"])
def test_styles_part_rejects_dangling_override(moved: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Sales").write("A1", number=24)
    original = workbook.to_bytes()
    if moved:
        source = _rename_styles_part(original, "xl/custom.xml")
    else:
        source = _unlink_styles(original, keep_part=False)
    with ZipFile(BytesIO(original)) as archive:
        original_types = archive.read("[Content_Types].xml").decode()
    data = replace_zip_part(source, "[Content_Types].xml", lambda _: original_types)

    # Act / Assert
    _assert_invalid_styles_package(data, "missing styles part xl/styles.xml")


def _assert_invalid_styles_package(data: bytes, error: str) -> None:
    config = ruxcel.BatchConfig(end_column="A")
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_read_bytes(data)
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_edit_bytes(data)
    with pytest.raises(OSError, match=error):
        ruxcel.Workbook.open_template_bytes(data)
    with (
        pytest.raises(ValueError, match=error),
        ruxcel.scan_batches(data, sheet="Sales", config=config) as batches,
    ):
        next(batches)


def test_worksheet_applies_direct_number_formats() -> None:
    # Arrange
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    custom = ruxcel.Style(number_format="0.000")

    # Act
    worksheet.write("A1", number=1.5, style=custom)
    worksheet.write("A2", money=2)
    worksheet.write("A3", percent=0.5)
    worksheet.write("A1", number=3)

    # Assert
    assert worksheet.cell("A1").style.number_format == "0.000"
    assert worksheet.cell("A2").style.number_format == "$#,##0.00"
    assert worksheet.cell("A3").style.number_format == "0.00%"


def test_worksheet_serializes_direct_style_for_created_and_edited_cells() -> None:
    # Arrange
    style = ruxcel.Style(
        number_format="0.000",
        font=ruxcel.Font(bold=True, color=ruxcel.Color.hex("#8c0671")),
    )
    created = ruxcel.Workbook.new()
    created_sheet = created.add_worksheet("Report")
    created_sheet.write("A6", text="bobik", style=style)
    created_sheet.write("B6", number=1.5, style=style)
    created_sheet.write("C6", boolean=True, style=style)
    created_sheet.write("D6", blank=True, style=style)
    created_sheet.write("E6", date=date(2026, 9, 7), style=style)
    created_sheet.write("F6", datetime=datetime(2026, 9, 7, 12, 30, tzinfo=UTC), style=style)
    created_sheet.write("G6", formula="=1", style=style)
    created_sheet.write("H6", link="https://example.com", style=style)
    created_sheet.write("I6", error=ruxcel.ExcelError.NA, style=style)
    source = ruxcel.Workbook.new()
    source_sheet = source.add_worksheet("Report")
    source_sheet.write("A1", text="before")
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    edited.worksheet("Report").write("A1", text="after", style=style)

    # Act
    packages = [created.to_bytes(), edited.to_bytes()]
    reopened_created = ruxcel.Workbook.open_read_bytes(packages[0]).worksheet("Report")
    reopened_edited = ruxcel.Workbook.open_read_bytes(packages[1]).worksheet("Report")

    # Assert
    assert reopened_created.cell("A6").value == "bobik"
    assert reopened_created.cell("B6").number == 1.5
    assert reopened_created.cell("C6").boolean is True
    assert reopened_created.cell("E6").type is ruxcel.CellType.NUMBER
    assert reopened_created.cell("F6").type is ruxcel.CellType.NUMBER
    assert reopened_created.cell("G6").formula.expression == "=1"
    assert reopened_created.cell("H6").link.url == "https://example.com"
    assert reopened_created.cell("I6").error is ruxcel.ExcelError.NA
    assert reopened_edited.cell("A1").value == "after"
    for package in packages:
        with ZipFile(BytesIO(package)) as archive:
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            styles = ElementTree.fromstring(archive.read("xl/styles.xml"))
        cells = {cell.attrib["r"]: cell for cell in sheet.iter() if cell.tag.endswith("c")}
        references = {"A6", "B6"} if {"A6", "B6"}.issubset(cells) else {"A1"}
        style_ids = {int(cells[reference].attrib["s"]) for reference in references}
        cell_formats = next(element for element in styles if element.tag.endswith("cellXfs"))
        fonts = next(element for element in styles if element.tag.endswith("fonts"))
        formats = {
            element.attrib["numFmtId"]: element.attrib["formatCode"]
            for element in styles.iter()
            if element.tag.endswith("numFmt")
        }
        for style_id in style_ids:
            cell_format = cell_formats[style_id]
            assert formats[cell_format.attrib["numFmtId"]] == "0.000"
            font = fonts[int(cell_format.attrib["fontId"])]
            assert any(element.tag.endswith("b") for element in font)
            assert any(
                element.tag.endswith("color")
                and element.attrib.get("rgb", "").upper() == "FF8C0671"
                for element in font
            )


def test_named_styles_mapping_snapshot(tmp_path: Path) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("A1", number=3)
    data = source.to_bytes()
    path = tmp_path / "report.xlsx"
    path.write_bytes(data)
    style = ruxcel.Style(number_format="0.00")
    styles = UserDict({"amount": style})

    # Act / Assert
    with pytest.raises(TypeError, match=r"Workbook\.new.*named_styles"):
        ruxcel.Workbook.new(named_styles=[("amount", style)])  # type: ignore[arg-type]  # pairs
    with pytest.raises(TypeError, match=r"Workbook\.open_edit_bytes.*named_styles"):
        ruxcel.Workbook.open_edit_bytes(
            data,
            named_styles=UserDict({1: style}),  # type: ignore[dict-item]  # int key
        )
    with pytest.raises(TypeError, match=r"Workbook\.open_edit.*named_styles"):
        ruxcel.Workbook.open_edit(
            path,
            named_styles=MappingProxyType({"amount": "0.00"}),  # type: ignore[dict-item]  # text
        )

    # Act
    fresh = ruxcel.Workbook.new(named_styles=styles)
    fresh.add_worksheet("Report").write("A1", number=3)
    edited = ruxcel.Workbook.open_edit_bytes(data, named_styles=MappingProxyType(styles))
    opened = ruxcel.Workbook.open_edit(path, named_styles=styles)
    styles.clear()
    for book in fresh, edited, opened:
        book.worksheet("Report").cell("A1").set_named_style("amount")

    # Assert
    assert path.read_bytes() == data
    for book in fresh, edited, opened:
        assert book.worksheet("Report").cell("A1").style.number_format == "0.00"
        assert _xml_values_formats_and_bold(book.to_bytes())["A1"] == ("3", "0.00", False)


def test_worksheet_applies_named_styles() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(
        named_styles={"amount": ruxcel.Style(number_format="0.000")},
    )
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.write("A1", number=1)
    worksheet.cell("A1").set_named_style("amount")

    # Assert
    assert worksheet.cell("A1").style.number_format == "0.000"
    with pytest.raises(KeyError):
        worksheet.cell("A1").set_named_style("missing")


@pytest.mark.parametrize("insert_row", [False, True], ids=["range", "inserted"])
@pytest.mark.parametrize("read_first", [False, True], ids=["unread", "read"])
def test_worksheet_named_style_replaces_pending_style(insert_row: bool, read_first: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", number=7, style=ruxcel.Style(number_format="0.0000"))
    edited = ruxcel.Workbook.open_edit_bytes(
        source.to_bytes(), named_styles={"price": ruxcel.Style(number_format="0.00000")}
    )
    sheet = edited.worksheet("Report")
    bold = ruxcel.Font(bold=True)
    if insert_row:
        sheet.cell("A1").patch_style(ruxcel.Style(font=bold))
        edited.commit()
        sheet.insert_rows(2)
    else:
        sheet.range("A1:A2").set_style(ruxcel.Style(number_format="0.0000", font=bold))
    if read_first:
        sheet.cell("A2")

    # Act
    sheet.set_named_style("A2", "price")
    immediate = sheet.cell("A2")
    output = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(output).worksheet("Report")

    # Assert
    for cell in immediate, restored.cell("A2"):
        assert cell.type is ruxcel.CellType.EMPTY
        assert cell.style.number_format == "0.00000"
        assert cell.style.font is not None
        assert cell.style.font.bold is False
    assert_package_relationships(output)
    assert _xml_values_formats_and_bold(output) == {
        "A1": ("7", "0.0000", True),
        "A2": (None, "0.00000", False),
    }


def test_worksheet_missing_named_style_preserves_pending_style() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(named_styles={"price": ruxcel.Style(number_format="0.00000")})
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=7)
    sheet.range("A1:A1").set_style(ruxcel.Style(number_format="0.0000"))

    # Act / Assert
    with pytest.raises(KeyError, match="missing"):
        sheet.set_named_style("A1", "missing")
    assert _number_and_format(sheet.cell("A1")) == (7, "0.0000")
    output = workbook.to_bytes()
    assert_package_relationships(output)
    assert _xml_values_formats_and_bold(output)["A1"] == ("7", "0.0000", False)


def test_range_applies_named_style_and_public_unset_patches() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(
        named_styles={"header": ruxcel.Style(font=ruxcel.Font(bold=True))},
    )
    worksheet = workbook.add_worksheet("Report")
    worksheet.write(
        "A1",
        text="one",
        style=ruxcel.Style(font=ruxcel.Font(italic=True, color=ruxcel.Color.hex("#112233"))),
    )
    worksheet.write("B1", text="two", style=ruxcel.Style(number_format="0.00"))

    # Act
    worksheet.range("A1:B1").set_named_style("header")
    worksheet.cell("A1").patch_style(
        ruxcel.Style(font=ruxcel.Font(bold=ruxcel.UNSET, color=None)),
    )

    # Assert
    font = _cell_font(worksheet.cell("A1"))
    assert font.bold is True
    assert font.italic is False
    assert font.color is None
    assert worksheet.cell("B1").style.number_format == "General"
    with pytest.raises(KeyError):
        worksheet.range("A1:B1").set_named_style("missing")
    assert _cell_font(worksheet.cell("A1")).bold is True
    reopened = ruxcel.Workbook.open_edit_bytes(
        workbook.to_bytes(),
        named_styles=MappingProxyType({"plain": ruxcel.Style(number_format="0.000")}),
    )
    reopened.worksheet("Report").cell("A1").set_named_style("plain")
    assert reopened.worksheet("Report").cell("A1").style.number_format == "0.000"


def test_style_apply_keeps_original_and_uses_recursive_patch_rules() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    font = ruxcel.Font(italic=True, color=ruxcel.Color.rgb(17, 34, 51))
    sheet.write("A1", number=3, style=ruxcel.Style(font=font, number_format="0.000"))
    base = sheet.cell("A1").style
    patch = ruxcel.Style(font=ruxcel.Font(bold=True, italic=None))

    # Act
    derived = base.apply(patch)
    sheet.range("B1:C1").set_style(derived)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert_package_relationships(saved)
    assert base.font is not None
    assert base.font.italic is True
    assert base.font.bold is False
    for report in sheet, restored:
        original = _cell_font(report.cell("A1"))
        assert original.italic is True
        assert original.bold is False
        for address in "B1", "C1":
            current = report.cell(address)
            changed = _cell_font(current)
            assert changed.italic is False
            assert changed.bold is True
            assert str(changed.color) == "#112233"
            assert current.style.number_format == "0.000"


@pytest.mark.parametrize(
    "construct",
    [
        lambda: ruxcel.Color.rgba(1, 2, 3, 0.5),
        lambda: ruxcel.Font(size=0),
        lambda: ruxcel.BorderSide(style="solid"),
        lambda: ruxcel.Alignment(rotation=91),
        lambda: ruxcel.Style(number_format=""),
    ],
    ids=["alpha", "font-size", "border", "rotation", "number-format"],
)
def test_invalid_style_properties_raise_value_error(
    construct: Callable[
        [], ruxcel.Color | ruxcel.Font | ruxcel.BorderSide | ruxcel.Alignment | ruxcel.Style
    ],
) -> None:
    # Act / Assert
    with pytest.raises(ValueError, match=r"^(Color|Font|BorderSide|Alignment|Style):"):
        construct()


def test_cell_patches_and_resets_number_format() -> None:
    # Arrange
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    worksheet.write(
        "A1",
        number=1,
        style=ruxcel.Style(
            number_format="0.000",
            font=ruxcel.Font(bold=True, color=ruxcel.Color.hex("#112233")),
        ),
    )

    # Act
    worksheet.cell("A1").patch_style(ruxcel.Style())

    # Assert
    assert worksheet.cell("A1").style.number_format == "0.000"
    worksheet.cell("A1").patch_style(ruxcel.Style(number_format=None))
    assert worksheet.cell("A1").style.number_format == "General"
    font = worksheet.cell("A1").style.font
    assert font is not None
    assert font.bold is True
    assert font.color is not None
    assert str(font.color) == "#112233"


def test_cell_patches_nested_font_values() -> None:
    # Arrange
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    worksheet.write(
        "A1",
        number=1,
        style=ruxcel.Style(font=ruxcel.Font(color=ruxcel.Color.hex("#112233"))),
    )

    # Act
    worksheet.cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))

    # Assert
    font = worksheet.cell("A1").style.font
    assert font is not None
    assert font.bold is True
    assert font.color is not None
    assert str(font.color) == "#112233"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("commit", [False, True], ids=["pending", "committed"])
def test_styled_blanks_survive_save(opened: bool, commit: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    style = ruxcel.Style(number_format="0.00", font=ruxcel.Font(bold=True))

    # Act
    sheet.range("A1:A1").set_style(style)
    sheet.write("C2", blank=True, style=style)
    sheet.write("B3", number=7, style=style)
    sheet.write("B3", number=None)
    if commit:
        workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    expected = dict.fromkeys(("A1", "C2", "B3"), (None, "0.00", True))
    assert _xml_values_formats_and_bold(data) == expected
    for current in sheet, restored:
        for address in expected:
            cell = current.cell(address)
            assert cell.type is ruxcel.CellType.EMPTY
            assert cell.style.number_format == "0.00"
            assert cell.style.font is not None
            assert cell.style.font.bold is True


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("area", ["B2:D5", "B2:H12"])
def test_range_clear_sparse_values_styles_and_links(opened: bool, area: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.000")
    sheet.set_row_height(3, 25)
    sheet.write("C3", link="https://old.example.com")
    sheet.write("D4", blank=True, style=style)
    sheet.write("B5", formula=ruxcel.Formula("=1+1", 2), style=style)
    sheet.write("I6", link="https://keep.example.com")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    sheet.write("C3", text="patched")
    sheet.range("A2:C2").set_style(style)
    sheet.range("A2:B3").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    sheet.write_row("A4", [7, 8])

    # Act
    sheet.range(area).clear()

    # Assert
    for address in ("B2", "C2", "B3", "C3", "B4", "D4", "B5"):
        cell = sheet.cell(address)
        assert cell.type is ruxcel.CellType.EMPTY
        assert cell.style.number_format == "General"
        assert cell.style.font is not None
        assert cell.style.font.bold is False

    # Act
    sheet.write("B5", formula="=3")
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.row_height(3) == 25
        assert current.cell("A4").number == 7
        assert current.cell("B5").formula.expression == "=3"
        assert not current.cell("B5").formula.has_cached_value
        assert current.cell("B5").style.number_format == "General"
        assert current.cell("I6").link.url == "https://keep.example.com"
        for address in ("B2", "C2", "B3", "C3", "B4", "D4"):
            assert current.cell(address).type is ruxcel.CellType.EMPTY
    assert_package_relationships(data)
    cells = _xml_values_formats_and_bold(data)
    assert set(cells) == {"A2", "A3", "A4", "B5", "I6"}
    assert cells["A2"] == (None, "0.000", True)
    assert cells["A3"] == (None, None, True)
    with ZipFile(BytesIO(data)) as archive:
        links = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    assert [item.get("Target") for item in links] == ["https://keep.example.com"]


@pytest.mark.parametrize("by_range", [False, True], ids=["cell", "range"])
def test_range_clear_removes_explicit_blank_cells_from_source_xml(by_range: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    rows = (
        '<sheetData><row r="2" hidden="1"><c r="A2"/>'
        '<c r="B2" t="n"><v/></c><c r="C2" t="inlineStr"><is/></c>'
        '<c r="D2" t="d"><v>2026-12-17</v></c><c r="E2"><v>5</v></c>'
        '<c r="F2"></c></row></sheetData>'
    )
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<sheetData/>", rows))
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")

    # Act
    if by_range:
        sheet.range("A2:D2").clear()
    else:
        for address in ("A2", "B2", "C2", "D2"):
            sheet.cell(address).clear()
    output = workbook.to_bytes()

    # Assert
    row = _rows_with_heights(output, {})[2]
    assert row.get("hidden") == "1"
    assert [cell.get("r") for cell in row.findall("{*}c")] == ["E2", "F2"]
    assert row.findtext("{*}c[@r='E2']/{*}v") == "5"

    # Act
    sheet.write("D2", number=4)
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    assert restored.cell("D2").number == 4
    assert restored.cell("E2").number == 5


@pytest.mark.parametrize("clear_range", [False, True], ids=["clear-cell", "clear-range"])
@pytest.mark.parametrize("commit", [False, True], ids=["pending", "committed"])
def test_open_edit_restyles_cleared_cells(clear_range: bool, commit: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    previous = ruxcel.Style(number_format="0.0000")
    report.write("A1", number=7, style=previous)
    report.write("B1", link="https://old.example.com", style=previous)
    report.write("C1", number=8, style=previous)
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    sheet = edited.worksheet("Report")
    sheet.range("A1:B2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))

    # Act
    if clear_range:
        sheet.range("A1:A1").clear()
    else:
        sheet.cell("A1").clear()
    sheet.range("A1:A1").set_style(ruxcel.Style(number_format="0.000"))
    sheet.cell("B1").clear()
    sheet.cell("B1").patch_style(ruxcel.Style(number_format="0.00"))
    sheet.cell("C1").clear()
    sheet.cell("C1").set_style(ruxcel.Style(number_format="0.0"))
    if commit:
        edited.commit()
    outputs = edited.to_bytes(), edited.to_bytes()

    # Assert
    expected = {"A1": "0.000", "B1": "0.00", "C1": "0.0"}
    for data in outputs:
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            rels = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
        assert xml.find("{*}hyperlinks") is None
        assert not any(rel.attrib["Type"].endswith("/hyperlink") for rel in rels)
        cells = _xml_values_formats_and_bold(data)
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        for address, code in expected.items():
            assert cells[address] == (None, code, False)
            for current in sheet, restored:
                cell = current.cell(address)
                assert cell.type is ruxcel.CellType.EMPTY
                assert cell.style.number_format == code
                assert cell.style.font is not None
                assert cell.style.font.bold is False
        assert cells["A2"] == cells["B2"] == (None, None, True)


@pytest.mark.parametrize("clear_range", [False, True], ids=["clear-cell", "clear-range"])
def test_open_edit_write_after_clear_does_not_restore_style(clear_range: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    original = ruxcel.Style(number_format="0.000", font=ruxcel.Font(name="Arial"))
    for address in ("A1", "B1", "C1", "D1"):
        report.write(address, number=7, style=original)
    edited = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    sheet = edited.worksheet("Report")

    # Act
    if clear_range:
        sheet.range("A1:C1").clear()
    else:
        for address in ("A1", "B1", "C1"):
            sheet.cell(address).clear()
    sheet.write("A1", blank=True)
    sheet.write("B1", text="New")
    sheet.write("C1", number=8)
    sheet.write("D1", blank=True)
    data = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.cell("A1").type is ruxcel.CellType.EMPTY
        assert current.cell("B1").value == "New"
        assert current.cell("C1").number == 8
        for address in ("A1", "B1", "C1"):
            style = current.cell(address).style
            assert style.number_format == "General"
            assert style.font is not None
            assert style.font.name == "Calibri"
        kept = current.cell("D1")
        assert kept.type is ruxcel.CellType.EMPTY
        assert kept.style.number_format == "0.000"
        assert kept.style.font is not None
        assert kept.style.font.name == "Arial"
    cells = _xml_values_formats_and_bold(data)
    for address in ("A1", "B1", "C1"):
        assert cells[address][1] is None
    assert cells["D1"] == (None, "0.000", False)


@pytest.mark.parametrize(
    "suffix",
    ["", '+LEN("A\r\nB_x000D_")', pytest.param('+LEN("A\r\nB")+{1,2}', id="crlf-array")],
)
def test_styled_dynamic_formula_keeps_array_metadata_and_cache(suffix: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.000")

    # Act
    report.write("A1", formula=ruxcel.Formula(f"=SEQUENCE(2){suffix}", "001"), style=style)
    created = workbook.to_bytes()
    editable = ruxcel.Workbook.open_edit_bytes(created)
    editable.worksheet("Report").cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    edited = editable.to_bytes()

    # Assert
    for data, bold in ((created, False), (edited, True)):
        assert_package_relationships(data)
        with ZipFile(BytesIO(data)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            assert "xl/metadata.xml" in archive.namelist()
        cell = xml.find(".//{*}c[@r='A1']")
        assert cell is not None
        assert cell.get("cm") == "1"
        assert cell.get("t") == "str"
        assert cell.findtext("{*}f[@t='array'][@ref='A1']") == f"_xlfn.SEQUENCE(2){suffix}"
        assert _xml_values_formats_and_bold(data)["A1"] == ("001", "0.000", bold)
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1")
        assert restored.formula.cached_value == "001"
        assert restored.style.number_format == "0.000"
        assert restored.style.font is not None
        assert restored.style.font.bold is bold


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_direct_styles_on_table_header_and_totals(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_matrix(
        "B2",
        [["Name", "Sum"], ["X", 5]],
        table=ruxcel.TableSpec(name="Items", header_first_row=True, totals={"Sum": "sum"}),
    )
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    bold = ruxcel.Font(bold=True)
    expected = {"C2": "0.0000", "B4": "0.00%", "C4": "0.00%"}

    # Act
    sheet.cell("C2").set_style(ruxcel.Style(font=bold, number_format="0.0000"))
    sheet.range("B4:C4").set_style(ruxcel.Style(font=bold, number_format="0.00%"))
    pending = {address: sheet.cell(address).style for address in expected}
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        table = ElementTree.fromstring(archive.read("xl/tables/table1.xml"))
    assert table.get("ref") == "B2:C4"
    assert table.get("totalsRowCount") == "1"
    assert table.find(".//{*}tableColumn[@name='Sum'][@totalsRowFunction='sum']") is not None
    assert xml.findtext(".//{*}c[@r='C4']/{*}f") == "SUBTOTAL(109,[Sum])"
    assert restored.table("Items").spec.totals == {"Sum": "sum"}
    assert restored.cell("C2").value == "Sum"
    assert restored.cell("B4").type is ruxcel.CellType.EMPTY
    assert restored.cell("C4").formula.has_cached_value is False
    cells = _xml_values_formats_and_bold(data)
    assert cells["B4"][0] is None
    assert cells["C4"][0] is None
    for address, code in expected.items():
        assert cells[address][1:] == (code, True)
        for style in pending[address], sheet.cell(address).style, restored.cell(address).style:
            assert style.number_format == code
            assert style.font is not None
            assert style.font.bold is True


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
def test_reset_direct_style_keeps_default_colors(opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    color = ruxcel.Color.hex("#112233")
    original = ruxcel.Style(font=ruxcel.Font(color=color), fill=ruxcel.Fill(color=color))
    sheet.write("A1", text="Name", style=original)
    sheet.write("A2", text="Sum", style=original)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    sheet.cell("A1").set_style(ruxcel.Style.default())
    sheet.cell("A2").patch_style(ruxcel.Style(fill=ruxcel.Fill(color=None)))
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    for current in sheet, restored:
        reset = current.cell("A1").style
        assert reset.font is not None
        assert reset.font.color is None
        assert reset.fill is not None
        assert reset.fill.pattern is None
        assert reset.fill.color is None
        patched = current.cell("A2").style
        assert patched.font is not None
        assert str(patched.font.color) == "#112233"
        assert patched.fill is not None
        assert patched.fill.pattern == "solid"
        assert patched.fill.color is None


@pytest.mark.parametrize(("rotation", "encoded"), [(-90, "180"), (-25, "115"), (255, "255")])
def test_direct_alignment_rotation(rotation: int, encoded: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    alignment = ruxcel.Alignment(vertical="top", shrink=True, rotation=rotation)

    # Act
    sheet.write("A1", text="Title", style=ruxcel.Style(alignment=alignment))
    created = workbook.to_bytes()
    editable = ruxcel.Workbook.open_edit_bytes(created)
    editable.worksheet("Report").cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    edited = editable.to_bytes()

    # Assert
    for data in created, edited:
        _, xf = _xml_direct_style(data, "A1")
        assert xf.find(f"{{*}}alignment[@textRotation='{encoded}']") is not None
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1")
        direct = restored.style.alignment
        assert direct is not None
        assert direct.rotation == rotation
        assert direct.vertical == "top"
        assert direct.shrink is True


def _xml_direct_style(data: bytes, address: str) -> tuple[ElementTree.Element, ElementTree.Element]:
    with ZipFile(BytesIO(data)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        styles = ElementTree.fromstring(archive.read("xl/styles.xml"))
    cell = xml.find(f".//{{*}}c[@r='{address}']")
    assert cell is not None
    return styles, styles.findall("{*}cellXfs/{*}xf")[int(cell.attrib["s"])]


def _assert_full_direct_style_xml(data: bytes, address: str, code: str) -> None:
    styles, xf = _xml_direct_style(data, address)
    num_format = styles.find(f"{{*}}numFmts/{{*}}numFmt[@numFmtId='{xf.attrib['numFmtId']}']")
    assert num_format is not None
    assert num_format.get("formatCode") == code
    font = styles.findall("{*}fonts/{*}font")[int(xf.attrib["fontId"])]
    assert font.find("{*}name[@val='Arial']") is not None
    assert font.find("{*}sz[@val='12']") is not None
    assert font.find("{*}color[@rgb='FF112233']") is not None
    assert font.find("{*}u[@val='single']") is not None
    for prop in ("b", "i", "strike"):
        assert font.find(f"{{*}}{prop}") is not None
    fill = styles.findall("{*}fills/{*}fill")[int(xf.attrib["fillId"])]
    assert fill.find("{*}patternFill[@patternType='solid']/{*}fgColor[@rgb='FF112233']") is not None
    border = styles.findall("{*}borders/{*}border")[int(xf.attrib["borderId"])]
    assert border.find("{*}left[@style='thin']/{*}color[@rgb='FF112233']") is not None
    alignment = xf.find("{*}alignment")
    assert alignment is not None
    assert alignment.get("horizontal") == "center"
    assert alignment.get("wrapText") == "1"
    assert alignment.get("indent") == "2"
    assert alignment.get("textRotation") == "45"


def test_worksheet_round_trips_full_direct_style_and_formula_cache() -> None:
    # Arrange
    color = ruxcel.Color.rgba(17, 34, 51, 1.0)
    style = ruxcel.Style(
        number_format="0.000",
        font=ruxcel.Font(
            name="Arial",
            size=12,
            bold=True,
            italic=True,
            underline="single",
            strike=True,
            color=color,
        ),
        fill=ruxcel.Fill(pattern="solid", color=color),
        border=ruxcel.Border(left=ruxcel.BorderSide(style="thin", color=color)),
        alignment=ruxcel.Alignment(horizontal="center", wrap=True, indent=2, rotation=45),
    )
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write("A1", number=1, style=style)
    worksheet.write("A2", number=1, style=style)
    worksheet.write("A2", money=2)
    worksheet.write("B1", formula=ruxcel.Formula("=1+1", ""))
    worksheet.write("B2", formula=ruxcel.Formula("=TRUE", True))
    worksheet.write("B3", formula=ruxcel.Formula("=NA()", ruxcel.ExcelError.NA))
    worksheet.write("B4", formula=ruxcel.Formula("=1", 1))
    worksheet.write("B5", formula=ruxcel.Formula("=1"))

    # Act
    created = workbook.to_bytes()
    editable = ruxcel.Workbook.open_edit_bytes(created)
    editable_sheet = editable.worksheet("Report")
    editable_sheet.write("A1", number=2)
    editable_sheet.write("A2", percent=3)
    edited = editable.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(edited).worksheet("Report")

    # Assert
    for data, code in ((created, "$#,##0.00"), (edited, "0.00%")):
        _assert_full_direct_style_xml(data, "A1", "0.000")
        _assert_full_direct_style_xml(data, "A2", code)
    assert restored.cell("A1").number == 2
    assert restored.cell("A2").number == 3
    direct = restored.cell("A1").style
    assert direct.number_format == "0.000"
    assert direct.font is not None
    assert direct.font.name == "Arial"
    assert direct.font.size == 12
    assert direct.font.bold is True
    assert direct.font.italic is True
    assert direct.font.underline == "single"
    assert direct.font.strike is True
    assert direct.font.color is not None
    assert str(direct.font.color) == "#112233"
    assert direct.fill is not None
    assert direct.fill.pattern == "solid"
    assert str(direct.fill.color) == "#112233"
    assert direct.border is not None
    assert direct.border.left is not None
    assert direct.border.left.style == "thin"
    assert str(direct.border.left.color) == "#112233"
    assert direct.alignment is not None
    assert direct.alignment.horizontal == "center"
    assert direct.alignment.wrap is True
    assert direct.alignment.indent == 2
    assert direct.alignment.rotation == 45
    semantic = restored.cell("A2").style
    assert semantic.number_format == "0.00%"
    assert semantic.font is not None
    assert semantic.font.name == "Arial"
    assert semantic.fill is not None
    assert semantic.fill.pattern == "solid"
    formula = restored.cell("B1").formula
    assert formula.has_cached_value is True
    assert formula.cached_value == ""
    assert restored.cell("B2").formula.cached_value is True
    assert restored.cell("B3").formula.cached_value is ruxcel.ExcelError.NA
    assert restored.cell("B4").formula.cached_value == 1
    assert restored.cell("B5").formula.has_cached_value is False

    # Act / Assert
    make_fill: Callable[..., ruxcel.Fill] = ruxcel.Fill
    with pytest.raises(TypeError):
        make_fill(colro=color)  # pyright: ignore[reportCallIssue]  # intentional invalid call


@pytest.mark.parametrize(
    "source_tag",
    ['<numFmt\nnumFmtId="164"', "<numFmt numFmtId='164'", '<numFmt numFmtId = "164"'],
    ids=["newline", "single-quotes", "spaces"],
)
def test_open_edit_keeps_style_number_format_ids_unique(source_tag: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=4, style=ruxcel.Style(number_format="0.0000"))
    sheet.write("B2", number=3)
    fixture = replace_zip_part(
        workbook.to_bytes(),
        "xl/styles.xml",
        lambda xml: xml.replace('<numFmt numFmtId="164"', source_tag),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    report = edited.worksheet("Report")

    # Act
    report.cell("B2").patch_style(ruxcel.Style(number_format="0.00%"))
    data = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    styles, first = _xml_direct_style(data, "A1")
    _, second = _xml_direct_style(data, "B2")
    assert first.attrib["numFmtId"] == "164"
    assert second.attrib["numFmtId"] != "164"
    formats = styles.findall("{*}numFmts/{*}numFmt")
    assert len(formats) == 2
    assert {fmt.attrib["numFmtId"]: fmt.attrib["formatCode"] for fmt in formats} == {
        "164": "0.0000",
        second.attrib["numFmtId"]: "0.00%",
    }
    for current in report, restored:
        assert _number_and_format(current.cell("A1")) == (4, "0.0000")
        assert _number_and_format(current.cell("B2")) == (3, "0.00%")


def _xml_style_ids(data: bytes) -> dict[str, int]:
    with ZipFile(BytesIO(data)) as archive:
        sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    return {cell.attrib["r"]: int(cell.attrib["s"]) for cell in sheet.findall(".//{*}c[@s]")}


@pytest.mark.parametrize("prefixed", [False, True], ids=["default", "prefixed"])
def test_open_edit_preserves_source_xf_flags_on_patch(prefixed: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.00", font=ruxcel.Font(italic=True))
    for address in "A1", "B1", "C1", "D1":
        sheet.write(address, number=7, style=style)

    def add_flags(xml: str) -> str:
        xml = xml.replace('applyFont="1"', 'applyFont="1" quotePrefix="1" pivotButton="1"')
        if prefixed:
            return ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode")
        return xml

    fixture = replace_zip_part(workbook.to_bytes(), "xl/styles.xml", add_flags)
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    report = edited.worksheet("Report")
    before = report.cell("A1").style
    no_op = edited.to_bytes()
    bold = ruxcel.Style(font=ruxcel.Font(bold=True))

    # Act
    report.cell("A1").patch_style(bold)
    report.range("C1:D1").patch_style(bold)
    report.cell("C1").patch_style(ruxcel.Style(number_format="0.000"))
    report.write("A1", number=11)
    edited.commit()
    first = edited.to_bytes()
    second = edited.to_bytes()
    reopened = ruxcel.Workbook.open_edit_bytes(second)

    # Assert
    assert before.number_format == "0.00"
    assert before.font is not None
    assert before.font.italic is True
    source_id = _xml_style_ids(fixture)["A1"]
    _, original = _xml_direct_style(fixture, "A1")
    for data in fixture, no_op, first, second, reopened.to_bytes():
        assert_package_relationships(data)
        assert _xml_style_ids(data)["B1"] == source_id
        _, neighbor = _xml_direct_style(data, "B1")
        assert neighbor.attrib == original.attrib
        for address in "A1", "B1", "C1", "D1":
            _, xf = _xml_direct_style(data, address)
            assert xf.get("quotePrefix") == "1"
            assert xf.get("pivotButton") == "1"
    for current in report, reopened.worksheet("Report"):
        assert _number_and_format(current.cell("A1")) == (11, "0.00")
        assert _number_and_format(current.cell("C1")) == (7, "0.000")
        for address in "A1", "B1", "C1", "D1":
            font = current.cell(address).style.font
            assert font is not None
            assert font.italic is True
            assert font.bold is (address != "B1")


def test_open_rejects_source_xf_id_outside_actual_base_styles() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", number=4, style=ruxcel.Style(number_format="0.00"))
    created = workbook.to_bytes()
    source_id = _xml_style_ids(created)["A1"]

    def dangling_reference(xml: str) -> str:
        styles = ElementTree.fromstring(xml)
        bases = styles.find("{*}cellStyleXfs")
        assert bases is not None
        bases.set("count", "13")
        styles.findall("{*}cellXfs/{*}xf")[source_id].set("xfId", "12")
        return ElementTree.tostring(styles, encoding="unicode")

    fixture = replace_zip_part(created, "xl/styles.xml", dangling_reference)

    # Act / Assert
    with pytest.raises(OSError, match=r"^open_edit: .*xfId"):
        ruxcel.Workbook.open_edit_bytes(fixture)
    with pytest.raises(OSError, match=r"^open_read: .*xfId"):
        ruxcel.Workbook.open_read_bytes(fixture)


@pytest.mark.parametrize("with_bases", [True, False], ids=["no-xfId", "no-base-styles"])
def test_open_edit_accepts_source_xf_without_base_style_reference(with_bases: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", number=4, style=ruxcel.Style(number_format="0.00"))

    def omit_reference(xml: str) -> str:
        styles = ElementTree.fromstring(xml)
        for xf in styles.findall("{*}cellXfs/{*}xf"):
            xf.attrib.pop("xfId", None)
        if not with_bases:
            for name in "cellStyles", "cellStyleXfs":
                part = styles.find(f"{{*}}{name}")
                assert part is not None
                styles.remove(part)
        return ElementTree.tostring(styles, encoding="unicode")

    fixture = replace_zip_part(workbook.to_bytes(), "xl/styles.xml", omit_reference)
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    report = edited.worksheet("Report")

    # Act
    report.cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(italic=True)))
    report.cell("B1").set_style(report.cell("A1").style)
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    for address in "A1", "B1":
        _, xf = _xml_direct_style(saved, address)
        if address == "A1" or not with_bases:
            assert xf.get("xfId") is None
        style = restored.cell(address).style
        assert style.number_format == "0.00"
        assert style.font is not None
        assert style.font.italic is True


def test_open_edit_preserves_untouched_source_xf_parts() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(
        number_format="0.00",
        fill=ruxcel.Fill(color=ruxcel.Color.hex("#123456")),
        border=ruxcel.Border(left=ruxcel.BorderSide(style="thin")),
        alignment=ruxcel.Alignment(wrap=True),
    )
    for address in "A1", "B1", "C1", "D1", "E1":
        sheet.write(address, number=7, style=style)
    created = workbook.to_bytes()
    source_id = _xml_style_ids(created)["A1"]

    def decorate(xml: str) -> str:
        styles = ElementTree.fromstring(xml)
        xf = styles.findall("{*}cellXfs/{*}xf")[source_id]
        xf.attrib.update(
            applyFont="0", applyFill="1", applyBorder="0", applyNumberFormat="0", applyAlignment="0"
        )
        alignment = xf.find("{*}alignment")
        assert alignment is not None
        alignment.set("readingOrder", "2")
        fill = styles.findall("{*}fills/{*}fill")[int(xf.attrib["fillId"])]
        pattern = fill.find("{*}patternFill")
        background = fill.find("{*}patternFill/{*}bgColor")
        assert pattern is not None
        assert background is not None
        pattern.set("patternType", "darkGrid")
        background.attrib = {"theme": "4", "tint": "-0.5"}
        return ElementTree.tostring(styles, encoding="unicode")

    fixture = replace_zip_part(created, "xl/styles.xml", decorate)
    _, original = _xml_direct_style(fixture, "A1")
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    report = edited.worksheet("Report")

    # Act
    report.cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(italic=True)))
    report.range("C1:C1").patch_style(
        ruxcel.Style(
            number_format="0.000",
            fill=ruxcel.Fill(pattern="solid", color=ruxcel.Color.hex("#ABCDEF")),
            border=ruxcel.Border(right=ruxcel.BorderSide(style="double")),
            alignment=ruxcel.Alignment(indent=3),
        )
    )
    report.cell("D1").patch_style(
        ruxcel.Style(
            font=ruxcel.Font(),
            fill=ruxcel.Fill(),
            border=ruxcel.Border(left=ruxcel.BorderSide()),
            alignment=ruxcel.Alignment(),
        )
    )
    report.cell("E1").patch_style(ruxcel.Style(alignment=None))
    edited.commit()
    saved = edited.to_bytes()

    # Assert
    for data in saved, ruxcel.Workbook.open_edit_bytes(saved).to_bytes():
        styles, updated = _xml_direct_style(data, "A1")
        assert updated.get("fontId") != original.get("fontId")
        assert updated.attrib == original.attrib | {
            "applyFont": "1",
            "fontId": updated.attrib["fontId"],
        }
        assert updated.find("{*}alignment[@wrapText='1'][@readingOrder='2']") is not None
        fill = styles.findall("{*}fills/{*}fill")[int(updated.attrib["fillId"])]
        background = fill.find("{*}patternFill[@patternType='darkGrid']/{*}bgColor")
        assert background is not None
        assert background.attrib == {"theme": "4", "tint": "-0.5"}
        assert _xml_style_ids(data)["B1"] == source_id
        _, neighbor = _xml_direct_style(data, "B1")
        assert neighbor.attrib == original.attrib
        _, untouched = _xml_direct_style(data, "D1")
        assert untouched.attrib == original.attrib
        assert untouched.find("{*}alignment[@readingOrder='2']") is not None
        _, reset = _xml_direct_style(data, "E1")
        assert reset.find("{*}alignment") is None
        _, patched = _xml_direct_style(data, "C1")
        assert patched.get("fontId") == original.get("fontId")
        assert patched.get("applyFont") == "0"
        assert patched.find("{*}alignment[@readingOrder='2'][@indent='3']") is not None
        for flag in "applyNumberFormat", "applyFill", "applyBorder", "applyAlignment":
            assert patched.get(flag) == "1"
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        font = restored.cell("A1").style.font
        assert font is not None
        assert font.italic is True
        direct = restored.cell("C1").style
        assert direct.number_format == "0.000"
        assert direct.fill is not None
        assert str(direct.fill.color) == "#ABCDEF"
        assert direct.border is not None
        assert direct.border.right is not None
        assert direct.border.right.style == "double"
        assert direct.alignment is not None
        assert direct.alignment.indent == 3


def test_open_edit_keeps_protection_and_flags_local_to_source_style() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(number_format="0.00", alignment=ruxcel.Alignment(wrap=True))
    for address in "A1", "B1", "C1":
        sheet.write(address, formula="=1", style=style)
    created = workbook.to_bytes()
    source_id = _xml_style_ids(created)["A1"]

    def protect(xml: str) -> str:
        styles = ElementTree.fromstring(xml)
        bases = styles.find("{*}cellStyleXfs")
        assert bases is not None
        ElementTree.SubElement(bases, bases[0].tag, bases[0].attrib)
        bases.set("count", str(len(bases)))
        xf = styles.findall("{*}cellXfs/{*}xf")[source_id]
        xf.attrib.update(xfId="1", quotePrefix="1", pivotButton="0", applyProtection="1")
        protection = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}protection"
        ElementTree.SubElement(xf, protection, locked="0", hidden="1")
        return ElementTree.tostring(styles, encoding="unicode")

    fixture = replace_zip_part(created, "xl/styles.xml", protect)
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    report = edited.worksheet("Report")

    # Act
    report.cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(italic=True)))
    direct = report.cell("A1").style
    report.cell("B1").clear()
    report.cell("B1").patch_style(direct)
    report.cell("D1").set_style(direct)
    saved = edited.to_bytes()

    # Assert
    for data in saved, ruxcel.Workbook.open_edit_bytes(saved).to_bytes():
        for address in "A1", "C1":
            _, xf = _xml_direct_style(data, address)
            assert xf.get("xfId") == "1"
            assert xf.get("quotePrefix") == "1"
            assert xf.get("pivotButton") == "0"
            assert xf.get("applyProtection") == "1"
            assert xf.find("{*}protection[@locked='0'][@hidden='1']") is not None
            assert xf.find("{*}alignment[@wrapText='1']") is not None
        for address in "B1", "D1":
            _, xf = _xml_direct_style(data, address)
            assert xf.get("xfId") == "0"
            assert xf.get("quotePrefix") is None
            assert xf.get("pivotButton") is None
            assert xf.get("applyProtection") is None
            assert xf.find("{*}protection") is None
        restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        for address in "A1", "B1", "D1":
            current = restored.cell(address).style
            assert current.number_format == "0.00"
            assert current.font is not None
            assert current.font.italic is True
            assert current.alignment is not None
            assert current.alignment.wrap is True


@pytest.mark.parametrize(
    ("section", "comment"),
    [
        ("cellXfs", '<!--<xf numFmtId="0"/>-->'),
        ("fonts", '<!--<font><name val="Wrong"/></font>-->'),
    ],
)
def test_open_edit_ignores_style_records_in_comments(section: str, comment: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", number=4)
    fixture = replace_zip_part(
        workbook.to_bytes(),
        "xl/styles.xml",
        lambda xml: xml.replace(f'<{section} count="2">', f"<{section}>").replace(
            f"</{section}>", f"{comment}</{section}>"
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    style = ruxcel.Style(number_format="0.000", font=ruxcel.Font(name="Arial"))

    # Act
    edited.worksheet("Report").write("C3", number=8, style=style)
    saved = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report").cell("C3")

    # Assert
    styles, xf = _xml_direct_style(saved, "C3")
    font = styles.findall("{*}fonts/{*}font")[int(xf.attrib["fontId"])]
    assert font.find("{*}name[@val='Arial']") is not None
    number_format = styles.find(f"{{*}}numFmts/{{*}}numFmt[@numFmtId='{xf.attrib['numFmtId']}']")
    assert number_format is not None
    assert number_format.get("formatCode") == "0.000"
    assert _number_and_format(restored) == (8, "0.000")
    assert restored.style.font is not None
    assert restored.style.font.name == "Arial"


@pytest.mark.parametrize("existing", [False, True], ids=["add-numFmts", "append-numFmt"])
def test_open_edit_adds_style_records_in_prefixed_stylesheet(existing: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if existing:
        sheet.write("A1", number=4, style=ruxcel.Style(number_format="0.000"))
    sheet.write("B2", number=3)
    fixture = replace_zip_part(
        workbook.to_bytes(),
        "xl/styles.xml",
        lambda xml: ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode"),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    style = ruxcel.Style(
        number_format="0.0000",
        font=ruxcel.Font(italic=True),
        fill=ruxcel.Fill(color=ruxcel.Color.hex("#112233")),
        border=ruxcel.Border(left=ruxcel.BorderSide(style="thin")),
    )

    # Act
    edited.worksheet("Report").cell("B2").patch_style(style)
    data = edited.to_bytes()

    # Assert
    styles, xf = _xml_direct_style(data, "B2")
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    assert all(element.tag.startswith(namespace) for element in styles.iter())
    for name in "numFmts", "fonts", "fills", "borders", "cellXfs":
        (section,) = styles.findall(namespace + name)
        assert section.get("count") == str(len(section))
    formats = styles.findall("{*}numFmts/{*}numFmt")
    assert len(formats) == (2 if existing else 1)
    assert formats[-1].get("numFmtId") == xf.get("numFmtId")
    assert formats[-1].get("formatCode") == "0.0000"


def test_open_edit_indexes_style_records_with_stale_counts_and_max_format_id() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", number=4)
    fixture = replace_zip_part(
        workbook.to_bytes(),
        "xl/styles.xml",
        lambda xml: xml.replace(
            '<fonts count="2">',
            '<numFmts count="0"><numFmt numFmtId="4294967295" formatCode="0.0"/></numFmts><fonts>',
        ).replace('<cellXfs count="2">', "<cellXfs count='0'>"),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    style = ruxcel.Style(number_format="0.0000", font=ruxcel.Font(italic=True))

    # Act
    edited.worksheet("Report").cell("A1").patch_style(style)
    data = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1")

    # Assert
    styles, xf = _xml_direct_style(data, "A1")
    for name in "numFmts", "fonts", "cellXfs":
        (section,) = styles.findall(f"{{*}}{name}")
        assert section.get("count") == str(len(section))
    formats = styles.findall("{*}numFmts/{*}numFmt")
    assert {fmt.attrib["numFmtId"]: fmt.attrib["formatCode"] for fmt in formats} == {
        "4294967295": "0.0",
        xf.attrib["numFmtId"]: "0.0000",
    }
    assert _number_and_format(restored) == (4, "0.0000")
    font = restored.style.font
    assert font is not None
    assert font.italic is True


@pytest.mark.parametrize(
    "section",
    [
        '<numFmts count="0"/>',
        "<numFmts count='0'/>",
        '<numFmts count = "0"/>',
        "<numFmts/>",
        '<numFmts count="18446744073709551615"></numFmts>',
        '<!-- <numFmts count="1"/> --><numFmts></numFmts>',
    ],
)
def test_open_edit_appends_style_to_empty_number_formats(section: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", number=7)
    fixture = replace_zip_part(
        workbook.to_bytes(),
        "xl/styles.xml",
        lambda xml: "\ufeff" + xml.replace("<fonts ", section + "<fonts "),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)

    # Act
    edited.worksheet("Report").cell("A1").patch_style(ruxcel.Style(number_format="0.0000"))
    data = edited.to_bytes()

    # Assert
    with ZipFile(BytesIO(data)) as archive:
        assert archive.read("xl/styles.xml").startswith(b"\xef\xbb\xbf")
    styles, xf = _xml_direct_style(data, "A1")
    (formats,) = styles.findall("{*}numFmts")
    assert formats.get("count") == "1"
    (number_format,) = formats.findall("{*}numFmt")
    assert number_format.get("numFmtId") == xf.attrib["numFmtId"]
    assert number_format.get("formatCode") == "0.0000"
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1")
    assert _number_and_format(restored) == (7, "0.0000")


def _xml_style_parts(
    data: bytes, address: str
) -> tuple[ElementTree.Element, ElementTree.Element, ElementTree.Element]:
    styles, xf = _xml_direct_style(data, address)
    font = styles.findall("{*}fonts/{*}font")[int(xf.attrib["fontId"])]
    fill = styles.findall("{*}fills/{*}fill")[int(xf.attrib["fillId"])]
    border = styles.findall("{*}borders/{*}border")[int(xf.attrib["borderId"])]
    return font, fill, border


@pytest.mark.parametrize("money", [False, True], ids=["patch", "money"])
def test_open_edit_reuses_paired_style_colors(money: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(
        font=ruxcel.Font(color=ruxcel.Color.hex("#112233")),
        fill=ruxcel.Fill(color=ruxcel.Color.hex("#002244")),
        border=ruxcel.Border(
            left=ruxcel.BorderSide(style="thin", color=ruxcel.Color.hex("#334455"))
        ),
    )
    sheet.write("A1", number=7, style=style)
    fixture = replace_zip_part(
        workbook.to_bytes(),
        "xl/styles.xml",
        lambda xml: (
            xml.replace('<color rgb="FF112233"/>', '<color rgb="FF112233"></color>')
            .replace('<color rgb="FF334455"/>', '<color theme="4" tint="-0.5"></color>')
            .replace('<fgColor rgb="FF002244"/>', '<fgColor rgb="FF002244"></fgColor>')
            .replace('<patternFill patternType="solid">', "<patternFill>")
        ),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    report = edited.worksheet("Report")

    # Act
    if money:
        report.write("A1", money=3)
    else:
        report.cell("A1").patch_style(ruxcel.Style(number_format="0.0000"))
    data = edited.to_bytes()

    # Assert
    font, fill, border = _xml_style_parts(data, "A1")
    assert font.find("{*}color[@rgb='FF112233']") is not None
    assert fill.find("{*}patternFill/{*}fgColor[@rgb='FF002244']") is not None
    assert border.find("{*}left/{*}color[@theme='4'][@tint='-0.5']") is not None
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1")
    assert restored.number == (3 if money else 7)
    assert restored.style.number_format == ("$#,##0.00" if money else "0.0000")
    assert restored.style.font is not None
    assert str(restored.style.font.color) == "#112233"
    assert restored.style.fill is not None
    assert str(restored.style.fill.color) == "#002244"


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        ({"indexed": "0"}, "#000000"),
        ({"indexed": "1"}, "#FFFFFF"),
        ({"indexed": "2", "tint": "-0.5"}, "#800000"),
        ({"indexed": "7"}, "#00FFFF"),
        ({"indexed": "10"}, "#FF0000"),
        ({"indexed": "10", "tint": "-0.5"}, "#800000"),
        ({"theme": "4", "tint": "-0.5"}, "#254061"),
    ],
    ids=["black", "white", "red-tint", "cyan", "indexed", "indexed-tint", "theme-tint"],
)
@pytest.mark.parametrize("prefixed", [False, True], ids=["default", "prefixed"])
def test_worksheet_normalizes_and_preserves_source_style_colors(
    source: dict[str, str], expected: str, prefixed: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    color = ruxcel.Color.hex("#112233")
    style = ruxcel.Style(
        font=ruxcel.Font(color=color),
        fill=ruxcel.Fill(color=color),
        border=ruxcel.Border(left=ruxcel.BorderSide(style="thin", color=color)),
    )
    worksheet.write("A1", number=1, style=style)
    attributes = " ".join(f'{name}="{value}"' for name, value in source.items())
    fixture = replace_zip_part(
        workbook.to_bytes(), "xl/styles.xml", lambda xml: xml.replace('rgb="FF112233"', attributes)
    )
    if prefixed:
        for part in "xl/styles.xml", "xl/theme/theme1.xml":
            fixture = replace_zip_part(
                fixture,
                part,
                lambda xml: ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode"),
            )
    editable = ruxcel.Workbook.open_edit_bytes(fixture)
    report = editable.worksheet("Report")

    # Act
    report.cell("A1").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    patched = editable.to_bytes()
    cell = report.cell("A1")
    cell.set_style(cell.style)
    materialized = editable.to_bytes()

    # Assert
    rgb = {"rgb": "FF" + expected[1:]}
    namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    for data, wanted, bold in (
        (fixture, source, False),
        (patched, source, True),
        (materialized, rgb, True),
    ):
        font, fill, border = _xml_style_parts(data, "A1")
        for field in (
            font.find("{*}color"),
            fill.find("{*}patternFill/{*}fgColor"),
            border.find("{*}left/{*}color"),
        ):
            assert field is not None
            assert field.attrib == wanted
            assert field.tag.startswith(namespace)
        direct = ruxcel.Workbook.open_read_bytes(data).worksheet("Report").cell("A1").style
        assert direct.font is not None
        assert str(direct.font.color) == expected
        assert direct.fill is not None
        assert str(direct.fill.color) == expected
        assert direct.border is not None
        assert direct.border.left is not None
        assert str(direct.border.left.color) == expected
        assert direct.font.bold is bold


def _source_font_color(attributes: str) -> bytes:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    style = ruxcel.Style(font=ruxcel.Font(color=ruxcel.Color.hex("#112233")))
    sheet.write("A1", number=7, style=style)
    return replace_zip_part(
        workbook.to_bytes(), "xl/styles.xml", lambda xml: xml.replace('rgb="FF112233"', attributes)
    )


def _assert_materialized_font_color(saved: bytes, expected: str) -> None:
    font, _, _ = _xml_style_parts(saved, "A1")
    color = font.find("{*}color")
    assert color is not None
    assert color.attrib == {"rgb": "FF" + expected[1:]}
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report").cell("A1")
    assert restored.style.font is not None
    assert str(restored.style.font.color) == expected


def test_style_resolves_indexed_color_in_workbook_palette() -> None:
    # Arrange
    palette = ["FF000000"] * 64
    palette[10] = "FF00FF00"
    entries = "".join(f'<rgbColor rgb="{value}"/>' for value in palette)
    override = f"<colors><indexedColors>{entries}</indexedColors></colors>"
    fixture = replace_zip_part(
        _source_font_color('indexed="10" tint="-0.5"'),
        "xl/styles.xml",
        lambda xml: xml.replace("</styleSheet>", override + "</styleSheet>"),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    cell = edited.worksheet("Report").cell("A1")

    # Act
    direct = cell.style
    cell.set_style(direct)
    saved = edited.to_bytes()

    # Assert
    assert direct.font is not None
    assert str(direct.font.color) == "#008000"
    _assert_materialized_font_color(saved, "#008000")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        (' lastClr="000000"', ""),
        ('<a:srgbClr val="F79646"/>', '<a:prstClr val="blue"/>'),
    ],
    ids=["no-fallback-for-window-text", "preset-accent-six"],
)
def test_style_resolves_theme_color_independently_of_other_roles(before: str, after: str) -> None:
    # Arrange
    fixture = replace_zip_part(
        _source_font_color('theme="4" tint="-0.5"'),
        "xl/theme/theme1.xml",
        lambda xml: xml.replace(before, after),
    )
    edited = ruxcel.Workbook.open_edit_bytes(fixture)
    cell = edited.worksheet("Report").cell("A1")

    # Act
    direct = cell.style
    cell.set_style(direct)
    saved = edited.to_bytes()

    # Assert
    assert direct.font is not None
    assert str(direct.font.color) == "#254061"
    _assert_materialized_font_color(saved, "#254061")


INVALID_INTEGER_ARGUMENTS = (
    (-1, ValueError),
    (2**80, ValueError),
    ("2", TypeError),
    (1.5, TypeError),
    (True, TypeError),
    (None, TypeError),
)


@pytest.mark.parametrize(
    "parameter",
    ["max_compressed_bytes", "max_uncompressed_bytes", "max_compression_ratio", "max_xml_depth"],
)
@pytest.mark.parametrize(("invalid", "error"), [*INVALID_INTEGER_ARGUMENTS, (0, ValueError)])
def test_load_limits_reject_invalid_integer(
    parameter: str, invalid: float | str | None, error: type[ValueError] | type[TypeError]
) -> None:
    # Arrange
    make_limits: Callable[..., ruxcel.LoadLimits] = ruxcel.LoadLimits

    # Act / Assert
    with pytest.raises(error, match=rf"^LoadLimits: {parameter} "):
        make_limits(**{parameter: invalid})  # pyright: ignore[reportArgumentType]  # intentional invalid call


def test_open_with_maximum_load_limits(tmp_path: Path) -> None:
    # Arrange
    path = tmp_path / "source.xlsx"
    path.write_bytes(load_limit_package())
    limits = ruxcel.LoadLimits(
        max_compressed_bytes=2**64 - 1,
        max_uncompressed_bytes=2**64 - 1,
        max_compression_ratio=2**64 - 1,
        max_xml_depth=sys.maxsize * 2 + 1,
    )

    # Act
    opened = ruxcel.Workbook.open_read(path, ruxcel.OpenOptions(load_limits=limits))

    # Assert
    assert opened.worksheet("Sales").cell("B2").value == "Original"


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize(
    ("operation", "parameter", "other_arguments"),
    [
        ("set_row_height", "row", {"height": 35}),
        ("row_height", "row", {}),
        ("insert_rows", "row", {}),
        ("insert_rows", "count", {"row": 2}),
        ("freeze_panes", "rows", {"columns": 0}),
        ("freeze_panes", "columns", {"rows": 0}),
    ],
)
@pytest.mark.parametrize(
    ("invalid", "error"), [*INVALID_INTEGER_ARGUMENTS, (1_048_577, ValueError)]
)
def test_worksheet_rejects_invalid_integer_without_changes(
    opened: bool,
    operation: str,
    parameter: str,
    other_arguments: dict[str, int],
    invalid: float | str | None,
    error: type[ValueError] | type[TypeError],
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A2", text="Keep")
    report.set_row_height(2, 20)
    report.freeze_panes(1, 1)
    workbook.commit()
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        report = workbook.worksheet("Report")
    method = getattr(report, operation)

    # Act / Assert
    with pytest.raises(error, match=rf"^{operation}: .*Report") as raised:
        method(**other_arguments, **{parameter: invalid})
    assert parameter in str(raised.value).partition(":")[2]
    assert report.cell("A2").value == "Keep"
    assert report.row_height(2) == 20
    assert report.frozen_panes() == (1, 1)
    workbook.commit()
    saved = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert reopened.cell("A2").value == "Keep"
    assert reopened.row_height(2) == 20
    assert reopened.frozen_panes() == (1, 1)
    rows = _rows_with_heights(saved, {2: 20})
    assert list(rows) == [2]
    (cell,) = rows[2].findall("{*}c")
    assert cell.get("r") == "A2"
    (pane,) = _sheet_views(saved).findall("{*}sheetView/{*}pane")
    assert pane.get("topLeftCell") == "B2"


def test_worksheet_rejects_zero_row_and_count() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="Keep")
    workbook.commit()

    # Act / Assert
    with pytest.raises(ValueError, match=r"set_row_height.*Report!0"):
        report.set_row_height(0, 20)
    with pytest.raises(ValueError, match=r"row_height.*Report!0"):
        report.row_height(0)
    with pytest.raises(ValueError, match=r"insert_rows.*Report!0"):
        report.insert_rows(0)
    with pytest.raises(ValueError, match=r"insert_rows.*count.*Report!1"):
        report.insert_rows(1, count=0)
    assert report.cell("A1").value == "Keep"
    saved = workbook.to_bytes()
    assert list(_rows_with_heights(saved, {})) == [1]
    assert ruxcel.Workbook.open_read_bytes(saved).worksheet("Report").cell("A1").value == "Keep"


def test_worksheet_accepts_last_row_for_insertion_and_height() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.set_row_height(1_048_575, 20)
    workbook.commit()

    # Act
    report.insert_rows(1_048_576)
    inherited = report.row_height(1_048_576)
    report.set_row_height(1_048_576, 25)
    saved = workbook.to_bytes()

    # Assert
    assert inherited == 20
    assert report.row_height(1_048_576) == 25
    _rows_with_heights(saved, {1_048_575: 20, 1_048_576: 25})
    reopened = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert reopened.row_height(1_048_576) == 25


def test_worksheet_serializes_layout_and_freeze_panes() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    # Act
    worksheet.set_column_width("A", 20)
    worksheet.set_row_height(1, 30)
    worksheet.freeze_panes(1, 1)
    result = workbook.to_bytes()

    # Assert
    assert worksheet.column_width("A") == 20
    assert worksheet.row_height(1) == 30
    with ZipFile(BytesIO(result)) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml")
    assert b"width=" in sheet
    assert b'ht="30"' in sheet
    assert b"<pane" in sheet

    reopened = ruxcel.Workbook.open_edit_bytes(result).worksheet("Report")
    assert reopened.column_width("A") is not None
    assert reopened.row_height(1) == 30
    assert reopened.frozen_panes() == (1, 1)


def _sheet_views(data: bytes, sheet: int = 1) -> ElementTree.Element:
    with ZipFile(BytesIO(data)) as archive:
        root = ElementTree.fromstring(archive.read(f"xl/worksheets/sheet{sheet}.xml"))
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    (views,) = root.findall(f"{main}sheetViews")
    return views


def _prefixed_sheet(xml: str) -> str:
    return ElementTree.tostring(ElementTree.fromstring(xml), encoding="unicode")


def _with_second_workbook_view(data: bytes) -> bytes:
    return replace_zip_part(
        data,
        "xl/workbook.xml",
        lambda xml: xml.replace("</bookViews>", "<workbookView/></bookViews>"),
    )


@pytest.mark.parametrize("paired", [False, True], ids=["self-closing", "paired"])
@pytest.mark.parametrize("state", ["split", "frozenSplit"])
def test_open_edit_freezes_split_at_same_coordinates_only_on_request(
    paired: bool,
    state: str,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").freeze_panes(1, 1)
    ending = "></pane>" if paired else "/>"
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace(
            'topLeftCell="B2" activePane="bottomRight" state="frozen"/>',
            f'state="{state}"{ending}',
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")

    # Act
    unchanged = workbook.to_bytes(), workbook.to_bytes()
    sheet.freeze_panes(1, 1)
    first = workbook.to_bytes()
    workbook.commit()
    second = workbook.to_bytes()
    sheet.freeze_panes(0, 0)
    cleared = workbook.to_bytes(), workbook.to_bytes()

    # Assert
    for output in (first, second):
        assert_package_relationships(output)
        (pane,) = _sheet_views(output).findall("{*}sheetView/{*}pane")
        assert pane.attrib == {
            "xSplit": "1",
            "ySplit": "1",
            "topLeftCell": "B2",
            "activePane": "bottomRight",
            "state": "frozen",
        }
        assert ruxcel.Workbook.open_read_bytes(output).worksheet("Report").frozen_panes() == (1, 1)
    original = _sheet_views(data)
    (split,) = original.findall("{*}sheetView/{*}pane")
    assert split.get("state") == state
    expected = (1, 1) if state == "frozenSplit" else None
    for output in unchanged:
        assert_package_relationships(output)
        assert ElementTree.tostring(_sheet_views(output)) == ElementTree.tostring(original)
        reopened = ruxcel.Workbook.open_read_bytes(output)
        assert reopened.worksheet("Report").frozen_panes() == expected
    for output in cleared:
        assert_package_relationships(output)
        views = _sheet_views(output)
        assert views.find(".//{*}pane") is None
        assert views.find(".//{*}selection[@pane]") is None
        assert ruxcel.Workbook.open_read_bytes(output).worksheet("Report").frozen_panes() is None


@pytest.mark.parametrize(
    ("counts", "splits", "top_left", "active"),
    [
        ((2, 0), {"ySplit": "2"}, "A3", "bottomLeft"),
        ((0, 2), {"xSplit": "2"}, "C1", "topRight"),
        ((2, 2), {"xSplit": "2", "ySplit": "2"}, "C3", "bottomRight"),
    ],
    ids=["rows", "columns", "both"],
)
@pytest.mark.parametrize("existing", [False, True], ids=["add", "change"])
@pytest.mark.parametrize("prefixed", [False, True], ids=["default", "prefixed"])
def test_open_edit_places_freeze_panes_inside_sheet_view(
    counts: tuple[int, int],
    splits: dict[str, str],
    top_left: str,
    active: str,
    existing: bool,
    prefixed: bool,
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    if existing:
        report.freeze_panes(1, 1)
    source.add_worksheet("Other").freeze_panes(*counts)
    data = source.to_bytes()
    if prefixed:
        data = replace_sheet_xml(data, _prefixed_sheet)
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")
    expected = {**splits, "topLeftCell": top_left, "activePane": active, "state": "frozen"}
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"

    # Act
    sheet.freeze_panes(*counts)
    immediate = sheet.frozen_panes()
    first = workbook.to_bytes()
    workbook.commit()
    second = workbook.to_bytes()

    # Assert
    assert immediate == counts
    other = _sheet_views(data, 2)
    (original_pane,) = other.findall(f"{main}sheetView/{main}pane")
    assert original_pane.attrib == expected
    for output in (first, second):
        assert_package_relationships(output)
        views = _sheet_views(output)
        (view,) = views
        assert view.tag == f"{main}sheetView"
        assert view.attrib == _sheet_views(data)[0].attrib
        (pane,) = view.findall(f"{main}pane")
        assert view[0] is pane
        assert pane.attrib == expected
        if active != "bottomRight":
            assert all(
                selection.get("pane") in (None, "topLeft", active)
                for selection in view.findall(f"{main}selection")
            )
        assert ElementTree.tostring(_sheet_views(output, 2)) == ElementTree.tostring(other)
        reopened = ruxcel.Workbook.open_read_bytes(output)
        assert reopened.worksheet("Report").frozen_panes() == counts
        assert reopened.worksheet("Other").frozen_panes() == counts


@pytest.mark.parametrize("prefixed", [False, True], ids=["default", "prefixed"])
@pytest.mark.parametrize("view_id", ["0", "00", " 0 "], ids=["zero", "padded", "spaces"])
def test_freeze_panes_preserves_other_workbook_view(prefixed: bool, view_id: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").freeze_panes(1, 1)
    data = _with_second_workbook_view(source.to_bytes())
    secondary = (
        '<sheetView workbookViewId="1"><pane state="frozen" ySplit="5" topLeftCell="A6"/>'
        '<selection pane="bottomLeft" activeCell="B9" sqref="B9"/></sheetView>'
    )
    data = replace_sheet_xml(
        data,
        lambda xml: (
            xml.replace("<sheetViews>", f"<sheetViews>{secondary}")
            .replace('workbookViewId="0"', f'workbookViewId="{view_id}"')
            .replace('xSplit="1" ySplit="1"', 'xSplit=" 1 " ySplit=" 1 "')
            .replace('topLeftCell="B2"', 'topLeftCell="D7"')
            .replace('activePane="bottomRight"', 'activePane="topRight"')
        ),
    )
    if prefixed:
        data = replace_sheet_xml(data, _prefixed_sheet)
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    report = workbook.worksheet("Report")
    original = _sheet_views(data)

    # Act
    before = report.frozen_panes()
    unchanged = workbook.to_bytes(), workbook.to_bytes()
    report.freeze_panes(0, 2)
    changed = workbook.to_bytes(), workbook.to_bytes()
    report.freeze_panes(0, 0)
    unfrozen = workbook.to_bytes()
    report.clear()
    cleared = workbook.to_bytes()

    # Assert
    assert before == (1, 1)
    for output in unchanged:
        assert_package_relationships(output)
        assert ElementTree.tostring(_sheet_views(output)) == ElementTree.tostring(original)
    for output, counts in (
        (changed[0], (0, 2)),
        (changed[1], (0, 2)),
        (unfrozen, None),
        (cleared, None),
    ):
        assert_package_relationships(output)
        other, primary = _sheet_views(output)
        assert ElementTree.tostring(other) == ElementTree.tostring(original[0])
        assert primary.get("workbookViewId") == view_id
        assert len(primary.findall("{*}pane")) == (0 if counts is None else 1)
        assert ruxcel.Workbook.open_read_bytes(output).worksheet("Report").frozen_panes() == counts


@pytest.mark.parametrize("variant", ["no-views", "only-secondary", "selection"])
def test_freeze_panes_inserts_before_selection_and_sheet_format(variant: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    data = _with_second_workbook_view(source.to_bytes())

    def prepare_views(xml: str) -> str:
        root = ElementTree.fromstring(xml)
        (views,) = root.findall("{*}sheetViews")
        if variant == "no-views":
            root.remove(views)
        elif variant == "only-secondary":
            views[0].set("workbookViewId", "1")
        else:
            name = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}selection"
            ElementTree.SubElement(views[0], name, activeCell="B1", sqref="B1")
        return ElementTree.tostring(root, encoding="unicode")

    workbook = ruxcel.Workbook.open_edit_bytes(replace_sheet_xml(data, prepare_views))

    # Act
    workbook.worksheet("Report").freeze_panes(1, 0)
    output = workbook.to_bytes()

    # Assert
    assert_package_relationships(output)
    with ZipFile(BytesIO(output)) as archive:
        root = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    names = [tag.tag.split("}")[-1] for tag in root[:3]]
    assert names == ["dimension", "sheetViews", "sheetFormatPr"]
    views = _sheet_views(output)
    (primary,) = views.findall("{*}sheetView[@workbookViewId='0']")
    (pane,) = primary.findall("{*}pane")
    assert pane.get("topLeftCell") == "A2"
    assert len(views) == (2 if variant == "only-secondary" else 1)
    if variant == "selection":
        assert primary[0] is pane
        assert primary[1].get("activeCell") == "B1"
    assert ruxcel.Workbook.open_read_bytes(output).worksheet("Report").frozen_panes() == (1, 0)


@pytest.mark.parametrize("prefixed", [False, True], ids=["unset-default", "rebound-prefix"])
def test_freeze_panes_uses_worksheet_namespace_for_missing_views(prefixed: bool) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    prefix = "x:" if prefixed else ""
    declaration = "xmlns:x" if prefixed else "xmlns"
    shadow = "urn:other" if prefixed else ""
    sheet = (
        f'<{prefix}worksheet {declaration}="{main}">'
        f'<m:sheetFormatPr xmlns:m="{main}" {declaration}="{shadow}" defaultRowHeight="15"/>'
        f"<{prefix}sheetData/></{prefix}worksheet>"
    )
    data = replace_sheet_xml(source.to_bytes(), lambda _: sheet)
    workbook = ruxcel.Workbook.open_edit_bytes(data)

    # Act
    unchanged = workbook.to_bytes()
    workbook.worksheet("Report").freeze_panes(1, 2)
    first = workbook.to_bytes()
    second = workbook.to_bytes()

    # Assert
    assert_package_relationships(unchanged)
    with ZipFile(BytesIO(unchanged)) as archive:
        original = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert original.find("{*}sheetViews") is None
    for output in (first, second):
        assert_package_relationships(output)
        views = _sheet_views(output)
        (pane,) = views.findall(f"{{{main}}}sheetView/{{{main}}}pane")
        assert pane.get("topLeftCell") == "C2"
        assert ruxcel.Workbook.open_read_bytes(output).worksheet("Report").frozen_panes() == (1, 2)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize("clear_sheet", [False, True], ids=["unfreeze", "clear"])
def test_worksheet_removes_freeze_panes(opened: bool, clear_sheet: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("B2", text="Keep")
    report.freeze_panes(1, 1)
    workbook.add_worksheet("Other").freeze_panes(3, 0)
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")

    # Act
    if clear_sheet:
        report.clear()
    else:
        report.freeze_panes(0, 0)
    immediate = report.frozen_panes()
    first = workbook.to_bytes()
    workbook.commit()
    second = workbook.to_bytes()

    # Assert
    assert immediate is None
    for output in (first, second):
        assert_package_relationships(output)
        views = _sheet_views(output)
        assert views.find(".//{*}pane") is None
        assert views.find(".//{*}selection[@pane]") is None
        reopened = ruxcel.Workbook.open_read_bytes(output)
        assert reopened.worksheet("Report").frozen_panes() is None
        assert reopened.worksheet("Report").cell("B2").value == ("" if clear_sheet else "Keep")
        assert reopened.worksheet("Other").frozen_panes() == (3, 0)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "edited"])
@pytest.mark.parametrize("invalid", [(1_048_576, 0), (0, 16_384)], ids=["all-rows", "all-columns"])
def test_freeze_panes_requires_a_visible_cell(opened: bool, invalid: tuple[int, int]) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    report = workbook.worksheet("Report")
    last = (1_048_575, 16_383)
    report.freeze_panes(*last)

    # Act / Assert
    with pytest.raises(ValueError, match="freeze_panes: rows or columns exceed worksheet bounds"):
        report.freeze_panes(*invalid)
    assert report.frozen_panes() == last
    output = workbook.to_bytes()
    assert_package_relationships(output)
    (pane,) = _sheet_views(output).findall("{*}sheetView/{*}pane")
    assert pane.get("topLeftCell") == "XFD1048576"
    assert ruxcel.Workbook.open_read_bytes(output).worksheet("Report").frozen_panes() == last


def test_open_edit_adds_layout_row_and_rejects_out_of_bounds_panes() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    workbook = ruxcel.Workbook.open_edit_bytes(source.to_bytes())
    worksheet = workbook.worksheet("Report")

    # Act
    worksheet.set_row_height(10, 30)
    result = workbook.to_bytes()

    # Assert
    with ZipFile(BytesIO(result)) as archive:
        assert b'<row r="10" ht="30" customHeight="1"></row>' in archive.read(
            "xl/worksheets/sheet1.xml"
        )
    with pytest.raises(ValueError, match="freeze_panes: rows or columns exceed worksheet bounds"):
        worksheet.freeze_panes(1_048_577, 0)
    with pytest.raises(ValueError, match="freeze_panes: rows or columns exceed worksheet bounds"):
        worksheet.freeze_panes(0, 16_385)


def test_worksheet_merges_and_unmerges_cells() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write("A1", text="Anchor")
    worksheet.write("B1", text="Removed")

    # Act
    worksheet.merge("A1:B1")

    # Assert
    assert worksheet.cell("A1").value == "Anchor"
    assert worksheet.cell("B1").value == ""
    with pytest.raises(ValueError, match="non-anchor"):
        worksheet.write("B1", text="Blocked")
    with ZipFile(BytesIO(workbook.to_bytes())) as archive:
        assert b'<mergeCell ref="A1:B1"/>' in archive.read("xl/worksheets/sheet1.xml")

    worksheet.unmerge("A1:B1")
    worksheet.write("B1", text="New")
    assert worksheet.cell("B1").value == "New"
    worksheet.range("C1:D1").merge()
    worksheet.range("C1:D1").unmerge()


@pytest.mark.parametrize("read_first", [False, True], ids=["unread", "read"])
@pytest.mark.parametrize(
    ("merged", "removed", "kept", "expression", "cache"),
    [
        ("A1:B1", "B1", "B2", "=C2+1", 22),
        ("A2:B2", "B2", "B1", "=C1+1", 11),
        ("B1:B2", "B2", "B1", "=C1+1", 11),
    ],
    ids=["remove-anchor", "remove-follower", "keep-merge-anchor"],
)
def test_merge_materializes_surviving_shared_formula(
    merged: str, removed: str, kept: str, expression: str, cache: int, read_first: bool
) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write_column("A1", [1, 2])
    report.write("B1", formula=ruxcel.Formula("=C1+1", 11))
    report.write("B2", formula=ruxcel.Formula("=C2+1", 22))
    shared = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<f>C1+1</f>", '<f t="shared" ref="B1:B2" si="0">C1+1</f>').replace(
            "<f>C2+1</f>", '<f t="shared" si="0"/>'
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(shared)
    sheet = workbook.worksheet("Report")
    if read_first:
        assert sheet.cell("B2").formula.expression == "=C2+1"

    # Act
    sheet.merge(merged)
    immediate = sheet.cell(kept).formula
    saved = workbook.to_bytes()
    workbook.commit()
    repeated = workbook.to_bytes()

    # Assert
    assert (immediate.expression, immediate.cached_value) == (expression, cache)
    assert sheet.cell(removed).type is ruxcel.CellType.EMPTY
    for data in saved, repeated:
        xml = ElementTree.fromstring(_checked_sheet_xml(data))
        assert xml.find(f".//{{*}}mergeCell[@ref='{merged}']") is not None
        assert xml.find(f".//{{*}}c[@r='{removed}']") is None
        assert xml.find(".//{*}f[@t='shared']") is None
        assert_formula_xml(xml, kept, expression[1:], "n", str(cache))
        reopened = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
        formula = reopened.cell(kept).formula
        assert (formula.expression, formula.cached_value) == (expression, cache)
        assert reopened.cell(removed).type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("reference", ["B2", "B2:C2"])
def test_merge_keeps_shared_formula_under_hyperlink(reference: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", number=1)
    report.write("B1", formula=ruxcel.Formula("=C1+1", 11))
    url = "https://example.com/report"
    report.write("B2", link=url)
    shared = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: (
            xml.replace("<f>C1+1</f>", '<f t="shared" ref="B1:B2" si="0">C1+1</f>')
            .replace(' t="s"><v>0</v>', '><f t="shared" si="0"/><v>22</v>')
            .replace('<hyperlink ref="B2"', f'<hyperlink ref="{reference}"')
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(shared)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.merge("A1:B1")
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert _link_xml(data) == {reference: (url, None)}
    xml = ElementTree.fromstring(_checked_sheet_xml(data))
    assert xml.find(".//{*}f[@t='shared']") is None
    assert_formula_xml(xml, "B2", "C2+1", "n", "22")
    for current in sheet, restored:
        assert current.cell("B2").link.url == url

    # Act
    sheet.write("B2", formula=ruxcel.Formula("=42", 42))
    changed = workbook.to_bytes()

    # Assert
    assert _link_xml(changed) == ({} if reference == "B2" else {"C2": (url, None)})
    _assert_report_formula(changed, "B2", "42", "42")


def test_merge_reports_array_without_range() -> None:
    # Arrange
    workbook = _report_with_array(None)
    sheet = workbook.worksheet("Report")
    before = _checked_sheet_xml(workbook.to_bytes())

    # Act
    with pytest.raises(ValueError, match=r"array formula has no range") as error:
        sheet.range("A2:B2").merge()

    # Assert
    assert str(error.value) == (
        "merge: Report!A2:B2: Report!B2: formula group: array formula has no range"
    )
    assert sheet.cell("A2").number == 7
    assert _checked_sheet_xml(workbook.to_bytes()) == before


def test_merge_clears_iso_date_spill_results_and_keeps_style() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("B1", formula="=SEQUENCE(3)")
    report.write("B3", number=3, style=ruxcel.Style(number_format="yyyy-mm-dd"))
    data = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: (
            xml.replace('ref="B1"', 'ref="B1:B3"')
            .replace(
                '<row r="3"',
                '<row r="2"><c r="B2" t="d"><v>2026-12-16</v></c></row><row r="3"',
            )
            .replace('<c r="B3"', '<c r="B3" t="d"')
            .replace("<v>3</v></c>", '<v>2026-12-17</v></c><c r="C3" t="d"><v>2026-12-18</v></c>')
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.merge("A1:B1")
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    xml = ElementTree.fromstring(_checked_sheet_xml(saved))
    assert xml.find(".//{*}c[@r='B2']") is None
    assert xml.find(".//{*}c[@r='B3']/{*}v") is None
    assert xml.findtext(".//{*}c[@r='C3']/{*}v") == "2026-12-18"
    for current in sheet, restored:
        assert current.cell("B3").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").style.number_format == "yyyy-mm-dd"


def test_merge_validates_only_surviving_shared_formula_lengths() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    expression = "1+" * 4095 + "C9"
    report.write("B1", formula=ruxcel.Formula("=" + expression, 11))
    report.write("B2", formula=ruxcel.Formula("=0", 22))
    shared = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<f>", '<f t="shared" ref="B1:B2" si="0">', 1).replace(
            "<f>0</f>", '<f t="shared" si="0"/>'
        ),
    )
    workbook = ruxcel.Workbook.open_edit_bytes(shared)
    sheet = workbook.worksheet("Report")
    sheet.merge("D1:E1")
    before = _checked_sheet_xml(workbook.to_bytes())

    # Act / Assert
    with pytest.raises(ValueError, match=r"merge: Report!A1:B1: Report!B2: formula.*8192"):
        sheet.merge("A1:B1")

    # Assert
    assert sheet.cell("B1").formula.cached_value == 11
    assert sheet.cell("B2").formula.cached_value == 22
    assert _checked_sheet_xml(workbook.to_bytes()) == before
    assert ElementTree.fromstring(before).find(".//{*}f[@t='shared'][@ref='B1:B2']") is not None

    # Act
    sheet.merge("A2:B2")
    saved = workbook.to_bytes()

    # Assert
    _assert_report_formula(saved, "B1", expression, "11")
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")
    assert restored.cell("B1").formula.expression == "=" + expression
    assert restored.cell("B2").type is ruxcel.CellType.EMPTY


def _report_with_merge_formula_groups(kind: str) -> ruxcel.Workbook:
    source = ruxcel.Workbook.new()
    report = source.add_worksheet("Report")
    report.write("A1", number=1)
    report.write("B1", formula="=SEQUENCE(3)")
    report.write("B3", number=3, style=ruxcel.Style(number_format="0.000"))
    report.write("C3", formula=ruxcel.Formula("=D3+1", 33))
    report.write("C4", formula=ruxcel.Formula("=D4+1", 44))

    def group_formulas(xml: str) -> str:
        if kind == "array":
            xml = xml.replace('<c r="B1" cm="1">', '<c r="B1">')
        return (
            xml.replace('ref="B1"', 'ref="B1:B3"')
            .replace("<f>D3+1</f>", '<f t="shared" ref="C3:C4" si="0">D3+1</f>')
            .replace("<f>D4+1</f>", '<f t="shared" si="0"/>')
        )

    return ruxcel.Workbook.open_edit_bytes(replace_sheet_xml(source.to_bytes(), group_formulas))


@pytest.mark.parametrize(
    ("kind", "merged"),
    [
        ("array", "A1:B1"),
        ("array", "A2:C2"),
        ("array", "B1:B3"),
        ("array", "A2:C3"),
        ("spill", "A2:C2"),
        ("spill", "B1:B3"),
        ("spill", "A1:B3"),
        ("spill", "A2:C3"),
    ],
)
def test_merge_rejects_protected_formula_changes_atomically(kind: str, merged: str) -> None:
    # Arrange
    workbook = _report_with_merge_formula_groups(kind)
    sheet = workbook.worksheet("Report")
    sheet.write_column("A2", [20, 30])
    before = _checked_sheet_xml(workbook.to_bytes())

    # Act / Assert
    with pytest.raises(ValueError, match=rf"merge: Report!{merged}: .*{kind} formula"):
        sheet.range(merged).merge()

    # Assert
    assert sheet.cell("A3").number == 30
    assert sheet.cell("B1").formula.expression.endswith("SEQUENCE(3)")
    assert _number_and_format(sheet.cell("B3")) == (3, "0.000")
    assert sheet.cell("C3").formula.cached_value == 33
    workbook.commit()
    assert _checked_sheet_xml(workbook.to_bytes()) == before

    # Act / Assert
    with pytest.raises(ValueError, match=rf"{kind} formula"):
        sheet.cell("B2").clear()


@pytest.mark.parametrize("kind", ["array", "spill"])
def test_merge_keeps_protected_formula_at_top_left(kind: str) -> None:
    # Arrange
    workbook = _report_with_merge_formula_groups(kind)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.merge("B1:C1")
    data = workbook.to_bytes()

    # Assert
    assert sheet.cell("B1").formula.expression.endswith("SEQUENCE(3)")
    xml = ElementTree.fromstring(_checked_sheet_xml(data))
    assert xml.find(".//{*}f[@t='array'][@ref='B1:B3']") is not None
    restored = ruxcel.Workbook.open_edit_bytes(data).worksheet("Report")

    # Act / Assert
    for current in sheet, restored:
        with pytest.raises(ValueError, match=rf"{kind} formula"):
            current.write("B2", number=2)


@pytest.mark.parametrize(("kind", "merged"), [("array", "A1:B3"), ("spill", "A1:B1")])
def test_merge_clears_whole_array_or_spill_anchor(kind: str, merged: str) -> None:
    # Arrange
    workbook = _report_with_merge_formula_groups(kind)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.range(merged).merge()
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    for current in sheet, restored:
        assert current.cell("A1").number == 1
        assert current.cell("B1").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").style.number_format == ("0.000" if kind == "spill" else "General")
        assert current.cell("C4").formula.expression == "=D4+1"
    xml = ElementTree.fromstring(_checked_sheet_xml(data))
    assert xml.find(".//{*}f[@t='array']") is None
    assert xml.find(".//{*}f[@t='shared'][@ref='C3:C4']") is not None
    assert xml.find(f".//{{*}}mergeCell[@ref='{merged}']") is not None

    # Act
    sheet.unmerge(merged)
    sheet.write("B2", number=5)

    # Assert
    assert sheet.cell("B2").number == 5


def test_open_edit_merge_removes_interior_xml_cells() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source_sheet = source.add_worksheet("Report")
    source_sheet.write("A1", text="Anchor")
    source_sheet.write("B1", link="https://example.com")
    workbook = ruxcel.Workbook.open_edit_bytes(source.to_bytes())

    # Act
    workbook.worksheet("Report").merge("A1:B1")
    result = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(result).worksheet("Report")

    # Assert
    assert reopened.cell("A1").value == "Anchor"
    assert reopened.cell("B1").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(result)) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml")
    assert b'<c r="B1"' not in sheet
    assert b'<mergeCell ref="A1:B1"/>' in sheet


@pytest.mark.parametrize(
    "interior",
    [
        '<c r="B1048576"/>',
        '<c r="B1048576" t="d"><v>2026-12-17</v></c>',
        '<c r="B1048576"><v>5</v></c>',
    ],
    ids=["blank", "date", "number"],
)
def test_merge_then_clear_frees_last_row(interior: str) -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report")
    rows = f'<sheetData><row r="1048576"><c r="A1048576"><v>5</v></c>{interior}</row></sheetData>'
    data = replace_sheet_xml(source.to_bytes(), lambda xml: xml.replace("<sheetData/>", rows))
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.merge("A1048576:B1048576")
    sheet.cell("A1048576").clear()
    workbook.commit()
    before_insert = workbook.to_bytes()
    sheet.insert_rows(1)
    output = workbook.to_bytes()

    # Assert
    with ZipFile(BytesIO(before_insert)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
    assert xml.find(".//{*}c") is None
    assert _rows_with_heights(output, {}) == {}


@pytest.mark.parametrize("reference", ["B2", "B2:C2"])
def test_merge_then_clear_removes_interior_hyperlinks(reference: str) -> None:
    # Arrange
    workbook = _workbook_with_link_ref(reference)
    sheet = workbook.worksheet("Report")

    # Act
    sheet.merge("A2:C2")
    sheet.cell("A2").clear()
    workbook.commit()
    output = workbook.to_bytes()

    # Assert
    assert_package_relationships(output)
    assert sheet.cell("B2").type is ruxcel.CellType.EMPTY
    assert sheet.cell("C2").type is ruxcel.CellType.EMPTY
    with ZipFile(BytesIO(output)) as archive:
        xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        links = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
    assert xml.find("{*}hyperlinks") is None
    assert len(links) == 0


def test_merge_keeps_anchor_and_outside_link_after_interior_clear() -> None:
    # Arrange
    workbook = _workbook_with_link_ref("B2:D4")
    sheet = workbook.worksheet("Report")

    # Act
    sheet.range("B2:C3").merge()
    sheet.cell("C3").clear()
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, restored:
        for address in ("B2", "D2", "D3", "B4", "C4", "D4"):
            assert current.cell(address).link.url == "https://old.example.com"
        for address in ("C2", "B3", "C3"):
            assert current.cell(address).type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("style_range", [False, True], ids=["cell", "range"])
def test_merge_keeps_style_applied_to_interior_blanks(opened: bool, style_range: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", text="Anchor")
    sheet.write("B1", link="https://old.example.com", style=ruxcel.Style(number_format="0.00"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    style = ruxcel.Style(font=ruxcel.Font(name="Arial"), number_format="0.000")

    # Act
    sheet.range("A1:B1").merge()
    before_style = sheet.cell("B1").style
    if style_range:
        sheet.range("A1:B1").set_style(style)
    else:
        sheet.cell("B1").set_style(style)
    data = workbook.to_bytes()
    saved = ruxcel.Workbook.open_edit_bytes(data).to_bytes()

    # Assert
    assert before_style.number_format == "General"
    with pytest.raises(ValueError, match="non-anchor"):
        sheet.write("B1", text="Blocked")
    for package in data, saved:
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert xml.find(".//{*}mergeCell[@ref='A1:B1']") is not None
        assert xml.find("{*}hyperlinks") is None
        assert _xml_values_formats_and_bold(package)["B1"] == (None, "0.000", False)
        restored = ruxcel.Workbook.open_read_bytes(package).worksheet("Report")
        for current in sheet, restored:
            assert current.cell("A1").value == "Anchor"
            interior = current.cell("B1")
            assert interior.type is ruxcel.CellType.EMPTY
            assert interior.style.number_format == "0.000"
            assert interior.style.font is not None
            assert interior.style.font.name == "Arial"


def test_open_edit_unmerge_keeps_only_style_applied_after_merge() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("B1", link="https://old.example.com")
    report.cell("C1").set_style(ruxcel.Style(number_format="0.0000"))
    report.write("D1", text="old")
    edited = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = edited.worksheet("Report")
    sheet.write("B1", text="changed")

    # Act
    sheet.merge("A1:D1")
    sheet.cell("B1").set_style(ruxcel.Style(number_format="0.000"))
    sheet.unmerge("A1:D1")
    data = edited.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert _xml_values_formats_and_bold(data) == {"B1": (None, "0.000", False)}
    for current in sheet, restored:
        for address in ("B1", "C1", "D1"):
            assert current.cell(address).type is ruxcel.CellType.EMPTY
        assert current.cell("B1").style.number_format == "0.000"
        assert current.cell("C1").style.number_format == "General"


def test_cell_and_worksheet_clear_remove_content_and_layout() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write("A1", number=1, style=ruxcel.Style(number_format="0.00"))
    worksheet.write("B1", text="Merged")
    worksheet.merge("A1:B1")

    # Act
    worksheet.cell("A1").clear()

    # Assert
    assert worksheet.cell("A1").value == ""
    assert worksheet.cell("A1").style.number_format == "General"
    worksheet.write("B1", text="Unmerged")

    worksheet.set_column_width("A", 20)
    worksheet.set_row_height(1, 30)
    worksheet.freeze_panes(1, 1)
    worksheet.clear()

    assert worksheet.name == "Report"
    assert worksheet.cell("B1").value == ""
    assert worksheet.column_width("A") is None
    assert worksheet.row_height(1) is None
    assert worksheet.frozen_panes() is None


def test_worksheet_batch_writes_snapshot_values() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    row: list[str | int] = ["first", 2]

    # Act
    worksheet.write_row("A1", row)
    worksheet.write_column("A2", [True, "last"])
    worksheet.write_matrix("B2", [[3, "matrix"], [4, None]])
    row[0] = "changed"
    opened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    assert opened.cell("A1").value == "first"
    assert opened.cell("B1").number == 2
    assert opened.cell("A2").boolean is True
    assert opened.cell("B2").number == 3
    assert opened.cell("C2").value == "matrix"
    assert opened.cell("B3").number == 4


def test_worksheet_batch_writes_materialize_for_intersecting_operations() -> None:
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    worksheet.write_matrix("A1", [[1, 2]])
    assert worksheet.cell("A1").number == 1
    worksheet.write("A1", text="replacement")
    worksheet.write_matrix("A3", [[3, 4]])
    worksheet.clear()

    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")
    assert reopened.cell("A1").value == ""
    assert reopened.cell("B1").value == ""
    assert reopened.cell("A3").value == ""


def test_worksheet_batch_writes_common_scalar_values() -> None:
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone="Europe/Moscow"))
    worksheet = workbook.add_worksheet("Report")

    worksheet.write_row(
        "A1",
        [
            date(2026, 9, 21),
            datetime(2026, 9, 21, 12, 30, tzinfo=UTC),
            ruxcel.Formula("=1+1", 2),
            ruxcel.Link("https://example.com", "Example"),
            ruxcel.ExcelError.NA,
        ],
    )

    opened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")
    assert opened.cell("A1").date == date(2026, 9, 21)
    assert opened.cell("B1").datetime == datetime.combine(date(2026, 9, 21), time(15, 30))
    assert opened.cell("C1").formula.expression == "=1+1"
    assert opened.cell("C1").formula.cached_value == 2
    assert opened.cell("D1").link.url == "https://example.com"
    assert opened.cell("E1").error is ruxcel.ExcelError.NA


def test_worksheet_writes_two_dimensional_memoryview() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    source = array("i", [1, 2, 3, 4])
    values = memoryview(source).cast("B").cast("i", shape=(2, 2))

    # Act
    worksheet.write_matrix("A1", values)
    source[0] = 9
    opened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    assert opened.cell("A1").number == 1
    assert opened.cell("B1").number == 2
    assert opened.cell("A2").number == 3
    assert opened.cell("B2").number == 4


def _native_size_matrix(code: Literal["n", "N"], first: int) -> memoryview:
    source = memoryview(bytearray(pack(f"4{code}", first, 1, 2, 3)))
    view: object = source.cast(code, (2, 2))  # type: ignore[call-overload]  # typeshed omits n/N
    return cast(memoryview, view)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param(
            lambda: memoryview(((ctypes.c_int * 2) * 2).from_buffer_copy(pack("4i", -2, 3, 4, 5))),
            (-2, 3, 4, 5),
            id="signed",
        ),
        pytest.param(
            lambda: memoryview(
                ((ctypes.c_uint * 2) * 2).from_buffer_copy(pack("4I", 2**31, 3, 4, 5))
            ),
            (2**31, 3, 4, 5),
            id="unsigned",
        ),
        pytest.param(
            lambda: memoryview(
                ((ctypes.c_float * 2) * 2).from_buffer_copy(pack("4f", -1.25, 2, 3, 4))
            ),
            (-1.25, 2, 3, 4),
            id="float32",
        ),
        pytest.param(
            lambda: memoryview(
                ((ctypes.c_double * 2) * 2).from_buffer_copy(pack("4d", 1.5, 2, 3, 4.25))
            ),
            (1.5, 2, 3, 4.25),
            id="float64",
        ),
        pytest.param(
            lambda: memoryview(((ctypes.c_bool * 2) * 2).from_buffer_copy(b"\1\0\0\1")),
            (True, False, False, True),
            id="bool",
        ),
        pytest.param(lambda: _native_size_matrix("n", -7), (-7, 1, 2, 3), id="ssize_t"),
        pytest.param(lambda: _native_size_matrix("N", 2**31), (2**31, 1, 2, 3), id="size_t"),
        pytest.param(
            lambda: memoryview(
                numpy.ndarray(
                    (2, 2),
                    dtype=numpy.int32,
                    buffer=bytearray(pack("=x4i", -5, 6, 7, 8)),
                    offset=1,
                )
            ),
            (-5, 6, 7, 8),
            id="unaligned-native",
        ),
    ],
)
def test_write_matrix_snapshots_native_memoryview(
    opened: bool, source: Callable[[], memoryview], expected: tuple[int | float | bool, ...]
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")
    values = source()
    addresses = ("A1", "B1", "A2", "B2")

    # Act
    sheet.write_matrix("A1", values)
    values.cast("B")[:] = bytes(values.nbytes)
    pending = tuple(sheet.cell(address).value for address in addresses)
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == tuple(str(value).upper() for value in expected)
    xml = ElementTree.fromstring(_checked_sheet_xml(data))
    for address, value in zip(addresses, expected, strict=True):
        cell = xml.find(f".//{{*}}c[@r='{address}']")
        assert cell is not None
        if isinstance(value, bool):
            assert cell.get("t") == "b"
            assert cell.findtext("{*}v") == str(int(value))
            assert sheet.cell(address).boolean is restored.cell(address).boolean is value
        else:
            assert cell.get("t", "n") == "n"
            assert cell.findtext("{*}v") == str(value)
            assert sheet.cell(address).number == restored.cell(address).number == value


@pytest.mark.parametrize(
    ("address", "values"),
    [
        pytest.param(
            "XFD1",
            memoryview(((ctypes.c_double * 2) * 1).from_buffer_copy(pack("2d", 1, float("nan")))),
            id="ctypes-column",
        ),
        pytest.param("A1048576", memoryview(numpy.array([[1], [numpy.nan]])), id="numpy-row"),
    ],
)
def test_write_matrix_checks_memoryview_bounds_before_numbers(
    address: str, values: memoryview
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write(address, number=7)

    # Act
    with pytest.raises(
        ValueError, match=f"write_matrix: Report!{address}: range exceeds worksheet bounds"
    ):
        sheet.write_matrix(address, values)
    pending = sheet.cell(address).number
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == restored.cell(address).number == 7
    xml = ElementTree.fromstring(_checked_sheet_xml(data))
    assert [cell.get("r") for cell in xml.findall(".//{*}c")] == [address]


def test_write_matrix_empty_native_memoryview_preserves_row_bounds() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=7)
    no_rows = memoryview(((ctypes.c_int * 2) * 0)())
    no_columns = memoryview(((ctypes.c_int * 0) * 2)())

    # Act
    sheet.write_matrix("XFD1", no_rows)
    sheet.write_matrix("A1", no_columns)
    with pytest.raises(ValueError, match="worksheet bounds"):
        sheet.write_matrix("B1048576", no_columns)
    workbook.commit()

    # Assert
    assert sheet.cell("A1").number == 7
    assert sheet.cell("XFD1").type is ruxcel.CellType.EMPTY
    assert sheet.cell("B1048576").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize(
    "values",
    [
        pytest.param(memoryview(((ctypes.c_char * 2) * 2)()), id="char"),
        pytest.param(memoryview(numpy.ones((2, 2), dtype="float16")), id="float16"),
        pytest.param(
            memoryview(numpy.ones((2, 2), dtype=numpy.dtype("i4").newbyteorder("S"))),
            id="swapped",
        ),
        pytest.param(memoryview(numpy.ones((1, 2, 2))), id="three-dimensions"),
        pytest.param(memoryview(numpy.ones((2, 2))[:, ::-1]), id="non-contiguous"),
        pytest.param(
            memoryview(
                ((ctypes.c_double * 2) * 2).from_buffer_copy(pack("4d", 1, 2, 3, float("nan")))
            ),
            id="nonfinite-last",
        ),
    ],
)
def test_write_matrix_rejects_invalid_memoryview_atomically(values: memoryview) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A1", number=7)

    # Act
    with pytest.raises(ValueError, match="write_matrix: Report!A1:"):
        sheet.write_matrix("A1", values)
    pending = sheet.cell("A1").number
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == restored.cell("A1").number == 7
    xml = ElementTree.fromstring(_checked_sheet_xml(data))
    assert [cell.get("r") for cell in xml.findall(".//{*}c")] == ["A1"]


def test_worksheet_writes_arrow_pandas_and_polars_dataframes() -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    pandas = pytest.importorskip("pandas")
    polars = pytest.importorskip("polars")
    values = [
        pyarrow.table({"name": ["Ada", "Lin"], "count": [1, 2]}),
        pandas.DataFrame({"name": ["Ada", "Lin"], "count": [1, 2]}),
        polars.DataFrame({"name": ["Ada", "Lin"], "count": [1, 2]}),
    ]

    # Act
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    for column, dataframe in zip(("A", "D", "G"), values, strict=True):
        worksheet.write_dataframe(f"{column}1", dataframe)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for column in ("A", "D", "G"):
        assert reopened.cell(f"{column}1").value == "name"
        assert reopened.cell(f"{column}2").value == "Ada"
        assert reopened.cell(f"{column}3").value == "Lin"


@pytest.mark.parametrize("adapter", ["arrow", "pandas", "polars"])
@pytest.mark.parametrize(
    ("zone", "moment", "expected", "serial"),
    [
        (
            "UTC",
            datetime(2026, 1, 1, 22, tzinfo=timezone(timedelta(hours=3))),
            datetime.combine(date(2026, 1, 1), time(19)),
            46023 + 19 / 24,
        ),
        (
            "Europe/Moscow",
            datetime(2026, 1, 1, 22, tzinfo=UTC),
            datetime.combine(date(2026, 1, 2), time(1)),
            46024 + 1 / 24,
        ),
        (
            "America/New_York",
            datetime.combine(date(2026, 1, 1), time(22)),
            datetime.combine(date(2026, 1, 1), time(17)),
            46023 + 17 / 24,
        ),
        (
            "America/New_York",
            datetime(2026, 7, 1, 22, tzinfo=timezone(timedelta(hours=3))),
            datetime.combine(date(2026, 7, 1), time(15)),
            46204 + 15 / 24,
        ),
    ],
    ids=["utc", "next-day", "winter", "summer"],
)
def test_dataframe_timestamp_uses_workbook_timezone(
    adapter: str, zone: str, moment: datetime, expected: datetime, serial: float
) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    values = {"ts": [None, moment]}
    if adapter == "arrow":
        frame = pyarrow.table(values)
    else:
        frame = pytest.importorskip(adapter).DataFrame(values)

    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
    sheet = workbook.add_worksheet("Report")
    sheet.write("C2", text="Old")
    addresses = ("A3", "B3", "C3")
    config = ruxcel.BatchConfig(start_row=2, end_column="C")

    # Act
    sheet.write("A3", datetime=moment)
    sheet.write_matrix("B3", [[moment]])
    sheet.write_dataframe("C1", frame)
    visible = [(sheet.cell(a).type, sheet.cell(a).datetime) for a in addresses]
    missing = sheet.cell("C2").type
    workbook.commit()
    data = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")
    with ruxcel.scan_batches(data, sheet="Report", config=config) as batches:
        gap, streamed = next(batches).rows

    # Assert
    assert missing is gap[2].type is ruxcel.CellType.EMPTY
    assert visible == [(ruxcel.CellType.DATETIME, expected)] * 3
    assert_package_relationships(data)
    xml = _xml_values_formats_and_bold(data)
    for current in sheet, reopened:
        assert current.cell("C2").type is ruxcel.CellType.EMPTY
        for address in addresses:
            assert current.cell(address).type is ruxcel.CellType.DATETIME
            assert current.cell(address).datetime == expected
    for address, cell in zip(addresses, streamed, strict=True):
        assert cell.type is ruxcel.CellType.DATETIME
        assert cell.datetime == expected
        value, code, _ = xml[address]
        assert value is not None
        assert float(value) == serial
        assert code == "yyyy-mm-dd hh:mm:ss"


def test_template_arrow_timestamps_keep_precision_and_dates() -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    source = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone="America/New_York"))
    source.add_worksheet("Report")
    workbook = ruxcel.Template.compile(source).render({})
    sheet = workbook.worksheet("Report")
    frame = pyarrow.record_batch(
        {
            "seconds": pyarrow.array([1], type=pyarrow.timestamp("s")),
            "millis": pyarrow.array([1_234], type=pyarrow.timestamp("ms")),
            "micros": pyarrow.array([1_234_567], type=pyarrow.timestamp("us", tz="UTC")),
            "nanos": pyarrow.array([-1], type=pyarrow.timestamp("ns")).dictionary_encode(),
            "day": [date(1970, 1, 1)],
        }
    )
    local_day = date(1969, 12, 31)
    expected = {
        "A2": datetime.combine(local_day, time(19, 0, 1)),
        "B2": datetime.combine(local_day, time(19, 0, 1, 234000)),
        "C2": datetime.combine(local_day, time(19, 0, 1, 234567)),
        "D2": datetime.combine(local_day, time(18, 59, 59, 999999)),
    }

    # Act
    sheet.write_dataframe("A1", frame)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, reopened:
        assert current.cell("E2").type is ruxcel.CellType.DATE
        assert current.cell("E2").date == date(1970, 1, 1)
        assert {a: current.cell(a).datetime for a in expected} == expected


@pytest.mark.parametrize(("fold", "expected"), [(0, time(3, 30)), (1, time(1, 30))])
def test_datetime_in_spring_gap_uses_instant_even_in_workbook_zone(
    fold: int, expected: time
) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    zone = "America/New_York"
    moment = datetime(2026, 3, 8, 2, 30, tzinfo=ZoneInfo(zone), fold=fold)
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
    sheet = workbook.add_worksheet("Report")

    # Act
    sheet.write("A2", datetime=moment)
    sheet.write_matrix("B2", [[moment]])
    sheet.write_dataframe("C1", pyarrow.table({"ts": [moment]}))
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, reopened:
        for address in ("A2", "B2", "C2"):
            assert current.cell(address).datetime == datetime.combine(moment.date(), expected)


@pytest.mark.parametrize(
    ("zone", "ticks", "expected"),
    [
        (
            "Europe/Moscow",
            2**63 - 1,
            datetime.combine(date(2262, 4, 12), time(2, 47, 16, 854775)),
        ),
        (
            "America/New_York",
            -(2**63) + 1,
            datetime.combine(date(1677, 9, 20), time(19, 16, 41, 145224)),
        ),
    ],
    ids=["maximum", "minimum"],
)
def test_pandas_timestamp_shift_outside_nanosecond_range(
    zone: str, ticks: int, expected: datetime
) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    moment = pandas.Timestamp(ticks, unit="ns", tz="UTC")
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
    sheet = workbook.add_worksheet("Report")

    # Act
    sheet.write("A2", datetime=moment)
    sheet.write_matrix("B2", [[moment]])
    sheet.write_dataframe("C1", pandas.DataFrame({"ts": [moment]}))

    # Assert
    for address in ("A2", "B2", "C2"):
        assert sheet.cell(address).datetime == expected


def test_datetime_rejects_plain_date() -> None:
    # Arrange
    sheet = ruxcel.Workbook.new().add_worksheet("Report")

    # Act / Assert
    with pytest.raises(TypeError, match=r"^write: Report!A1: .*datetime"):
        sheet.write("A1", datetime=date(2026, 1, 1))  # type: ignore[call-overload]  # date only
    assert sheet.cell("A1").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("operation", ["write", "write_matrix", "write_dataframe"])
@pytest.mark.parametrize(
    ("zone", "moment"),
    [
        ("Europe/Moscow", datetime.combine(date.max, time(22))),
        ("America/New_York", datetime(1, 1, 1, 1, tzinfo=UTC)),
        ("America/New_York", datetime(9999, 12, 31, 22, tzinfo=ZoneInfo("America/New_York"))),
        ("Europe/Moscow", datetime(1, 1, 1, 1, tzinfo=ZoneInfo("Europe/Moscow"))),
    ],
    ids=["overflow", "underflow", "utc-overflow", "utc-underflow"],
)
def test_datetime_out_of_range_after_shift_is_atomic(
    operation: str, zone: str, moment: datetime
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
    sheet = workbook.add_worksheet("Report")
    sheet.write_column("B2", ["Keep", "Old", "Last"])
    valid = datetime(2026, 1, 1, tzinfo=moment.tzinfo)

    # Act / Assert
    if operation == "write":
        with pytest.raises(ValueError, match=rf"^{operation}: Report!B2: .*out of range"):
            sheet.write("B2", datetime=moment)
    elif operation == "write_matrix":
        with pytest.raises(ValueError, match=rf"^{operation}: Report!B2: .*out of range"):
            sheet.write_matrix("B2", [[valid], [moment]])
    else:
        frame = pytest.importorskip("pyarrow").table({"New": [valid, moment]})
        with pytest.raises(ValueError, match=rf"^{operation}: Report!B2: .*out of range"):
            sheet.write_dataframe("B2", frame)

    for current in sheet, ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report"):
        assert [current.cell(f"B{row}").value for row in (2, 3, 4)] == ["Keep", "Old", "Last"]


@pytest.mark.parametrize(
    ("zone", "unit", "ticks"),
    [
        ("America/New_York", "s", 253_402_300_800),
        ("Europe/Moscow", "s", -62_135_596_801),
        ("UTC", "us", 2**63 - 1),
        ("UTC", "ms", -(2**63)),
    ],
    ids=["year-10000", "year-0", "microseconds", "milliseconds"],
)
def test_dataframe_timestamp_out_of_range_before_shift_is_atomic(
    zone: str, unit: str, ticks: int
) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    column = pyarrow.chunked_array([[0], [ticks]], type=pyarrow.timestamp(unit))
    frame = pyarrow.table({"New": column})
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
    sheet = workbook.add_worksheet("Report")
    sheet.write_column("B2", ["Keep", "Old", "Last"])

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: .*out of range"):
        sheet.write_dataframe("B2", frame)

    for current in sheet, ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report"):
        assert [current.cell(f"B{row}").value for row in (2, 3, 4)] == ["Keep", "Old", "Last"]


@pytest.mark.parametrize("adapter", ["arrow", "pandas", "polars", "object", "category"])
@pytest.mark.parametrize(
    ("source_zone", "seconds"),
    [("Asia/Tokyo", 253_402_300_799), ("America/New_York", -62_135_596_800)],
    ids=["source-year-10000", "source-year-0"],
)
def test_dataframe_timestamp_outside_source_year_range_is_atomic(
    adapter: str, source_zone: str, seconds: int
) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    ticks = [0, seconds]
    if adapter == "pandas":
        pandas = pytest.importorskip("pandas")
        series = pandas.Series(pandas.to_datetime(ticks, unit="s", utc=True))
        frame = pandas.DataFrame({"Time": series.dt.tz_convert(source_zone)})
    else:
        column = pyarrow.array(ticks, type=pyarrow.timestamp("s", source_zone))
        frame = pyarrow.table({"Time": column})
        if adapter == "polars":
            frame = pytest.importorskip("polars").from_arrow(frame)
        elif adapter in ("object", "category"):
            pandas = pytest.importorskip("pandas")
            frame = pandas.DataFrame({"Time": pandas.Series(list(column), dtype=adapter)})

    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_column("B2", ["Keep", "Old", "Last"])

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: .*out of range"):
        sheet.write_dataframe("B2", frame)

    for current in sheet, ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report"):
        assert [current.cell(f"B{row}").value for row in (2, 3, 4)] == ["Keep", "Old", "Last"]


@pytest.mark.parametrize(
    ("source_zone", "valid", "invalid", "expected"),
    [
        (
            "Asia/Tokyo",
            253_402_268_399,
            253_402_268_400,
            datetime.combine(date.max, time(14, 59, 59)),
        ),
        (
            "America/New_York",
            -62_135_579_038,
            -62_135_579_039,
            datetime.combine(date.min, time(4, 56, 2)),
        ),
        ("+05:30", 253_402_280_999, 253_402_281_000, datetime.combine(date.max, time(18, 29, 59))),
        ("-03:30", -62_135_584_200, -62_135_584_201, datetime.combine(date.min, time(3, 30))),
        ("+23:59", 253_402_214_459, 253_402_214_460, datetime.combine(date.max, time(0, 0, 59))),
        ("-23:59", -62_135_510_460, -62_135_510_461, datetime.combine(date.min, time(23, 59))),
    ],
    ids=["tokyo", "new-york", "positive-offset", "negative-offset", "max-offset", "min-offset"],
)
def test_arrow_timestamp_source_limits(
    source_zone: str, valid: int, invalid: int, expected: datetime
) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    dtype = pyarrow.timestamp("s", source_zone)
    accepted = pyarrow.record_batch({"Time": pyarrow.array([valid], type=dtype)})
    rejected = pyarrow.record_batch(
        {"New": pyarrow.array([invalid], type=dtype).dictionary_encode()}
    )
    sheet = ruxcel.Workbook.new().add_worksheet("Report")

    # Act
    sheet.write_dataframe("A1", accepted)
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!A1: .*out of range"):
        sheet.write_dataframe("A1", rejected)

    # Assert
    assert sheet.cell("A1").value == "Time"
    assert sheet.cell("A2").datetime == expected


@pytest.mark.parametrize("zone", ["Unknown/Zone", "+01:60", "-00:99", "+24:00", "-24:01"])
def test_arrow_timestamp_invalid_source_zone_at_year_limit(zone: str) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    dtype = pyarrow.timestamp("s", zone)
    frame = pyarrow.table({"Time": pyarrow.array([253_402_288_800], type=dtype)})
    sheet = ruxcel.Workbook.new().add_worksheet("Report")
    sheet.write("B2", text="Keep")

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: .*timezone") as error:
        sheet.write_dataframe("B2", frame)
    assert zone in str(error.value)
    assert sheet.cell("B2").value == "Keep"


@pytest.mark.parametrize(
    ("zone", "seconds"),
    [("UTC", 253_402_300_800), ("Europe/Moscow", 253_402_300_799)],
    ids=["before-shift", "after-shift"],
)
def test_unrepresentable_pandas_timestamp_is_rejected(zone: str, seconds: int) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    moment = pandas.Timestamp(seconds, unit="s", tz="UTC")
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone=zone))
    sheet = workbook.add_worksheet("Report")
    sheet.write("B2", text="Keep")

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write: Report!B2: .*out of range"):
        sheet.write("B2", datetime=moment)
    with pytest.raises(ValueError, match=r"^write_matrix: Report!B2: .*out of range"):
        sheet.write_matrix("B2", [[moment]])
    assert sheet.cell("B2").value == "Keep"


@pytest.mark.parametrize("seconds", [-62_135_596_801, 253_402_300_800, 2**63 - 1])
@pytest.mark.parametrize("duplicate", [False, True])
@pytest.mark.parametrize("categorical", [False, True], ids=["object", "categorical"])
def test_pandas_object_timestamp_rejected_before_arrow_conversion(
    seconds: int, duplicate: bool, categorical: bool
) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    moment = pandas.Timestamp(numpy.datetime64(seconds, "s"))
    if categorical:
        categories = pandas.Index([moment], dtype=object)
        times = pandas.Categorical.from_codes([-1, 0], categories=categories)
    else:
        times = pandas.Series([pandas.NaT, moment], dtype=object)
    frame = pandas.DataFrame({"name": ["Ada", "Lin"], "ts": times})
    if duplicate:
        frame.columns = ["ts", "ts"]
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    original = [["Name", "Time"], ["First", "Early"], ["Last", "Late"]]
    sheet.write_matrix("A1", original)

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!A1: .*out of range"):
        sheet.write_dataframe("A1", frame)
    for current in sheet, ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report"):
        assert [[current.cell(f"{c}{r}").value for c in "AB"] for r in (1, 2, 3)] == original


@pytest.mark.parametrize("categorical", [False, True], ids=["object", "categorical"])
@pytest.mark.parametrize("reverse", [False, True], ids=["local-first", "utc-first"])
@pytest.mark.parametrize(
    ("zone", "edge", "normal"),
    [
        (
            "Asia/Tokyo",
            datetime(9999, 12, 31, 16, tzinfo=UTC),
            datetime.combine(date(2025, 12, 31), time(15)),
        ),
        (
            "America/New_York",
            datetime(1, 1, 1, 1, tzinfo=UTC),
            datetime.combine(date(2026, 1, 1), time(5)),
        ),
    ],
    ids=["maximum", "minimum"],
)
def test_pandas_mixed_timestamp_zones_keep_each_instant(
    zone: str, edge: datetime, normal: datetime, reverse: bool, categorical: bool
) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    moments = [datetime(2026, 1, 1, tzinfo=ZoneInfo(zone)), edge]
    expected = [normal, edge.replace(tzinfo=None)]
    if reverse:
        moments.reverse()
        expected.reverse()
    series = pandas.Series(moments, dtype=object)
    if categorical:
        series = series.astype("category")
    frame = pandas.DataFrame({"Time": series})
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")

    # Act
    sheet.write_matrix("A2", [[moment] for moment in moments])
    sheet.write_dataframe("B1", frame)
    workbook.commit()

    # Assert
    for column in "AB":
        assert [sheet.cell(f"{column}{row}").datetime for row in (2, 3)] == expected


@pytest.mark.parametrize("categorical", [False, True], ids=["object", "categorical"])
@pytest.mark.parametrize(
    ("zone", "ticks"),
    [("Asia/Tokyo", 253_402_300_799_000_000), ("America/New_York", -62_135_596_800_000_000)],
    ids=["source-year-10000", "source-year-0"],
)
def test_pandas_datetime_does_not_hide_invalid_arrow_timestamp_scalar(
    zone: str, ticks: int, categorical: bool
) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pyarrow = pytest.importorskip("pyarrow")
    first = datetime(2026, 1, 1, tzinfo=ZoneInfo(zone))
    last = pyarrow.scalar(ticks, type=pyarrow.timestamp("us", zone))
    times = pandas.Series([first, last], dtype=object)
    if categorical:
        times = pandas.Categorical.from_codes([0, 1], categories=pandas.Index(times, dtype=object))
    # Split the two timestamps across Arrow batches.
    ids = pandas.Series(pyarrow.chunked_array([[1], [2]]), dtype="int64[pyarrow]")
    frame = pandas.DataFrame({"Time": times, "Id": ids})
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write_column("B2", ["Keep", "Old", "Last"])

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: .*out of range"):
        sheet.write_dataframe("B2", frame)

    for current in sheet, ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report"):
        assert [current.cell(f"B{row}").value for row in (2, 3, 4)] == ["Keep", "Old", "Last"]
        assert current.cell("C2").type is ruxcel.CellType.EMPTY


def test_pandas_mixed_timestamp_scalar_keeps_python_datetime_zone() -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pyarrow = pytest.importorskip("pyarrow")
    local = datetime(2026, 1, 1, tzinfo=ZoneInfo("Asia/Tokyo"))
    edge = datetime(9999, 12, 31, 16, tzinfo=UTC)
    scalar = pyarrow.scalar(0, type=pyarrow.timestamp("us", "Asia/Tokyo"))
    categories = pandas.Index([local, edge, scalar], dtype=object)
    times = pandas.Categorical.from_codes([0, 2, 1], categories=categories)
    frame = pandas.DataFrame({"Time": times})
    sheet = ruxcel.Workbook.new().add_worksheet("Report")

    # Act
    sheet.write_dataframe("A1", frame)

    # Assert
    assert sheet.cell("A2").datetime == datetime.combine(date(2025, 12, 31), time(15))
    assert sheet.cell("A3").datetime == datetime.combine(date(1970, 1, 1), time())
    assert sheet.cell("A4").datetime == edge.replace(tzinfo=None)


def test_pandas_object_timestamp_does_not_hide_invalid_typed_column() -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    moment = datetime(9999, 12, 31, 16, tzinfo=UTC)
    series = pandas.Series(pandas.to_datetime([253_402_300_799], unit="s", utc=True))
    frame = pandas.DataFrame(
        {"raw": pandas.Series([moment], dtype=object), "typed": series.dt.tz_convert("Asia/Tokyo")}
    )
    frame.columns = ["Time", "Time"]
    sheet = ruxcel.Workbook.new().add_worksheet("Report")
    sheet.write("A1", text="Keep")

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!A1: .*out of range"):
        sheet.write_dataframe("A1", frame)
    assert sheet.cell("A1").value == "Keep"
    assert sheet.cell("B2").type is ruxcel.CellType.EMPTY


def test_pandas_categorical_ignores_unused_timestamp_zone() -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    unused = datetime(2026, 1, 1, tzinfo=ZoneInfo("Asia/Tokyo"))
    edge = datetime(9999, 12, 31, 16, tzinfo=UTC)
    categories = pandas.Index([unused, edge], dtype=object)
    times = pandas.Categorical.from_codes([-1, 1], categories=categories)
    frame = pandas.DataFrame({"Time": times})
    sheet = ruxcel.Workbook.new().add_worksheet("Report")

    # Act
    sheet.write_dataframe("A1", frame)

    # Assert
    assert sheet.cell("A2").type is ruxcel.CellType.EMPTY
    assert sheet.cell("A3").datetime == edge.replace(tzinfo=None)


def test_pandas_categorical_ignores_unused_out_of_range_timestamp() -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    invalid = pandas.Timestamp(253_402_300_800, unit="s")
    categories = pandas.Index([invalid, pandas.Timestamp("2026-01-01 22:00:00")], dtype=object)
    times = pandas.Categorical.from_codes([-1, 1], categories=categories)
    frame = pandas.DataFrame({"Time": times})
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone="Europe/Moscow"))
    sheet = workbook.add_worksheet("Report")
    sheet.write("A2", text="Old")

    # Act
    sheet.write_dataframe("A1", frame)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, reopened:
        assert current.cell("A1").value == "Time"
        assert current.cell("A2").type is ruxcel.CellType.EMPTY
        assert current.cell("A3").datetime == datetime.combine(date(2026, 1, 2), time(1))


def test_pandas_object_timestamp_with_duplicate_labels_and_missing_values() -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    moment = pandas.Timestamp("2026-01-01 22:00:00+00:00")
    frame = pandas.DataFrame({"name": ["Ada", "Lin"], "ts": [pandas.NaT, moment]}, dtype=object)
    frame.columns = ["ts", "ts"]
    workbook = ruxcel.Workbook.new(defaults=ruxcel.WorkbookDefaults(timezone="Europe/Moscow"))
    sheet = workbook.add_worksheet("Report")

    # Act
    sheet.write_dataframe("A1", frame)
    reopened = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    for current in sheet, reopened:
        assert current.cell("A1").value == current.cell("B1").value == "ts"
        assert current.cell("A2").value == "Ada"
        assert current.cell("A3").value == "Lin"
        assert current.cell("B2").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").datetime == datetime.combine(date(2026, 1, 2), time(1))


def test_pandas_timestamp_year_outside_integer_range() -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    moment = pandas.Timestamp(numpy.datetime64(2**63 - 1, "s"))
    sheet = ruxcel.Workbook.new().add_worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write: Report!B2: .*out of range"):
        sheet.write("B2", datetime=moment)
    with pytest.raises(ValueError, match=r"^write_matrix: Report!B2: .*out of range"):
        sheet.write_matrix("B2", [[moment]])
    assert sheet.cell("B2").type is ruxcel.CellType.EMPTY


def test_matrix_and_dataframe_snapshot_before_read_or_commit() -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    matrix = [["Order", ""]]
    frame = pandas.DataFrame({"Amount": [12, 14]}, index=["x", "y"])

    # Act
    sheet.write_matrix("A1", matrix)
    sheet.write_dataframe("C1", frame)
    matrix[0][:] = ["replaced", "other"]
    frame.iloc[0, 0] = 100
    frame.columns = ["Changed"]
    saved = workbook.to_bytes()
    workbook.commit()

    # Assert
    assert_package_relationships(saved)
    for report in sheet, ruxcel.Workbook.open_read_bytes(saved).worksheet("Report"):
        assert report.cell("A1").value == "Order"
        assert report.cell("B1").type is ruxcel.CellType.TEXT
        assert report.cell("B1").value == ""
        assert report.cell("C1").value == "Amount"
        assert report.cell("C2").number == 12
        assert report.cell("C3").number == 14
        assert report.cell("D1").type is ruxcel.CellType.EMPTY


def test_arrow_record_batch_maps_dictionary_decimal_and_missing_values() -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    values = pyarrow.record_batch(
        {
            "Category": pyarrow.array(["Tea", None]).dictionary_encode(),
            "Amount": [Decimal("42.50"), None],
            "Paid": [False, None],
        }
    )
    sheet.write_row("A3", ["old", 9, True])

    # Act
    sheet.write_dataframe("A1", values)
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert_package_relationships(saved)
    for report in sheet, restored:
        assert report.cell("A2").value == "Tea"
        assert report.cell("B2").number == 42.5
        assert report.cell("C2").boolean is False
        for column in "ABC":
            assert report.cell(f"{column}3").type is ruxcel.CellType.EMPTY


def test_empty_dataframe_writes_only_headers_and_requires_columns() -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("A2", text="Keep")

    # Act
    sheet.write_dataframe("A1", pyarrow.table({"Item": [], "Amount": []}))
    with pytest.raises(ValueError, match="write_dataframe: Report!A1"):
        sheet.write_dataframe("A1", pyarrow.table({}))
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert_package_relationships(saved)
    assert restored.cell("A1").value == "Item"
    assert restored.cell("B1").value == "Amount"
    assert restored.cell("A2").value == "Keep"
    assert not restored.tables()


@pytest.mark.parametrize("source", ["matrix", "dataframe"])
@pytest.mark.parametrize("key", ["rank", 2], ids=["name", "1-based-index"])
def test_table_sort_key_selects_rank(source: str, key: str | int) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    table = ruxcel.TableSpec(header_first_row=True, sort_by=[ruxcel.SortKey(key)])
    if source == "dataframe":
        pyarrow = pytest.importorskip("pyarrow")
        frame = pyarrow.table({"name": ["Ada", "Lin"], "rank": [2, 1]})
        # Act
        worksheet.write_dataframe("A1", frame, table=table)
    else:
        worksheet.write_matrix("A1", [["name", "rank"], ["Ada", 2], ["Lin", 1]], table=table)
    data = workbook.to_bytes()
    reopened = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    for sheet in worksheet, reopened:
        assert (sheet.cell("A1").value, sheet.cell("B1").value) == ("name", "rank")
        assert (sheet.cell("A2").value, sheet.cell("B2").number) == ("Lin", 1)
        assert (sheet.cell("A3").value, sheet.cell("B3").number) == ("Ada", 2)


@pytest.mark.parametrize(
    ("module", "extra"),
    [
        ("builtins", "arrow"),
        ("pandas.core.frame", "pandas"),
        ("polars.dataframe.frame", "polars"),
    ],
    ids=["arrow", "pandas", "polars"],
)
def test_worksheet_reports_missing_dataframe_extra(
    module: str, extra: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Arrange
    class MissingPyarrow:
        def find_spec(self, fullname: str, path: object = None, target: object = None) -> None:
            if fullname == "pyarrow":
                raise ModuleNotFoundError

    dataframe_type = type("DataFrame", (), {"__module__": module})
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    monkeypatch.delitem(sys.modules, "pyarrow", raising=False)
    monkeypatch.setattr(sys, "meta_path", [MissingPyarrow(), *sys.meta_path])

    # Act / Assert
    with pytest.raises(ImportError, match=rf"write_dataframe: install ruxcel\[{extra}\]"):
        worksheet.write_dataframe("A1", dataframe_type())  # pyright: ignore[reportArgumentType]  # intentional invalid call


@pytest.mark.parametrize("axis", ["index", "columns", "duplicate_columns"])
def test_worksheet_rejects_pandas_multiindex(axis: str) -> None:
    # Arrange
    pytest.importorskip("pyarrow")
    pandas = pytest.importorskip("pandas")
    workbook = table_workbook(opened=False)
    sheet = workbook.worksheet("Report")
    frame = pandas.DataFrame([[2, 3]], columns=["A", "B"])
    if axis == "index":
        frame.index = pandas.MultiIndex.from_tuples([("Sales", 1)])
    else:
        second = "A" if axis == "duplicate_columns" else "B"
        frame.columns = pandas.MultiIndex.from_tuples([("Sales", "A"), ("Sales", second)])
    before = table_parts(workbook.to_bytes())

    # Act
    with pytest.raises(ValueError, match="write_dataframe: Report!A1: pandas MultiIndex"):
        sheet.write_dataframe("A1", frame)

    # Assert
    assert table_parts(workbook.to_bytes()) == before


@pytest.mark.parametrize("opened", [False, True], ids=["new", "open_edit"])
@pytest.mark.parametrize("source", ["pandas", "arrow"])
def test_worksheet_writes_duplicate_dataframe_columns(opened: bool, source: str) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    workbook = table_workbook(opened)
    sheet = workbook.worksheet("Report")
    names = ["Name", "Name"]
    if source == "pandas":
        pandas = pytest.importorskip("pandas")
        frame = pandas.DataFrame([["Ada", 42]], columns=names)
    else:
        frame = pyarrow.table([["Ada"], [42]], names=names)
    spec = ruxcel.TableSpec(headers=["Name", "Count"], name="Sales")

    # Act
    sheet.write_dataframe("A1", frame)
    sheet.write_dataframe("A4", frame, table=spec)
    workbook.commit()
    saved = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(saved).worksheet("Report")

    # Assert
    assert [restored.cell(cell).value for cell in ("A1", "B1")] == names
    assert [restored.cell(cell).value for cell in ("A4", "B4")] == ["Name", "Count"]
    for row in (2, 5):
        assert restored.cell(f"A{row}").value == "Ada"
        assert restored.cell(f"B{row}").number == 42
    assert sorted(table.name for table in restored.tables()) == ["Sales", "Stock"]
    assert restored.table("Sales").spec.headers == ["Name", "Count"]
    definition = ElementTree.fromstring(table_parts(saved)["xl/tables/table2.xml"])
    assert definition.attrib["ref"] == "A4:B5"
    columns = definition.findall("{*}tableColumns/{*}tableColumn")
    assert [column.attrib["name"] for column in columns] == ["Name", "Count"]


@pytest.mark.parametrize("source", ["explicit", "pandas"])
def test_worksheet_rejects_duplicate_dataframe_table_headers(source: str) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    if source == "pandas":
        pandas = pytest.importorskip("pandas")
        frame = pandas.DataFrame([[1, 2]], columns=["value", "value"])
        spec = ruxcel.TableSpec(header_first_row=True)
    else:
        frame = pyarrow.table({"first": [1], "second": [2]})
        spec = ruxcel.TableSpec(headers=["value", "value"])

    # Act / Assert
    with pytest.raises(ValueError, match="write_dataframe: Report!A1: headers must be unique"):
        worksheet.write_dataframe("A1", frame, table=spec)


@pytest.mark.parametrize("schema", ["nested", "decimal64"])
def test_worksheet_rejects_unsupported_arrow_schema(schema: str) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    if schema == "decimal64":
        if not hasattr(pyarrow, "decimal64"):
            pytest.skip("This pyarrow version has no decimal64 type")
        column = pyarrow.array([Decimal(1_000_000_000_000_001)], type=pyarrow.decimal64(18))
        values = pyarrow.table({"v": column})
    else:
        values = pyarrow.table({"items": [["nested"]]})

    # Act / Assert
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: unsupported Arrow type"):
        worksheet.write_dataframe("B2", values)


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize(
    "value",
    [
        float("inf"),
        float("nan"),
        1_000_000_000_000_001,
        pytest.param(Decimal(1_000_000_000_000_001), id="decimal128"),
        pytest.param(Decimal(-(10**39 + 1)), id="decimal256"),
    ],
)
def test_dataframe_numeric_error_includes_destination_without_partial_writes(
    opened: bool, value: float | Decimal
) -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    frame = pyarrow.table({"v": [1, value]})
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("B2", number=7, style=ruxcel.Style(number_format="0.000"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: .*finite"):
        sheet.write_dataframe("B2", frame)
    pending = _number_and_format(sheet.cell("B2"))
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == (7, "0.000")
    assert_package_relationships(data)
    assert _xml_values_formats_and_bold(data) == {"B2": ("7", "0.000", False)}
    for current in sheet, restored:
        assert _number_and_format(current.cell("B2")) == (7, "0.000")
        for address in ("B3", "B4"):
            assert current.cell(address).type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("duplicate", [False, True], ids=["unique", "duplicate"])
@pytest.mark.parametrize(
    ("dtype", "value"),
    [
        pytest.param(None, float("nan"), id="inferred-float"),
        pytest.param("float32", float("nan"), id="float32"),
        pytest.param("object", float("nan"), id="object-float"),
        pytest.param(None, Decimal("NaN1"), id="decimal-payload"),
        pytest.param("object", Decimal("sNaN"), id="decimal-signaling"),
        pytest.param(None, Decimal("Infinity"), id="decimal-infinity"),
        pytest.param("object", Decimal("1e-500"), id="decimal-underflow"),
        pytest.param("object", 10**25 + 1, id="integer-overflow"),
        pytest.param("object", numpy.uint64(2**64 - 1), id="uint64-overflow"),
        pytest.param("category", Decimal("Infinity"), id="categorical-infinity"),
        pytest.param("category", 10**25 + 1, id="categorical-overflow"),
    ],
)
def test_pandas_numeric_errors_precede_arrow_conversion(
    opened: bool, duplicate: bool, dtype: str | None, value: float | Decimal | numpy.uint64
) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    frame = pandas.DataFrame({"label": ["a", "b"], "v": pandas.Series([1, value], dtype=dtype)})
    if duplicate:
        frame.columns = ["v", "v"]
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("C4", number=7, style=ruxcel.Style(number_format="0.000"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: .*finite"):
        sheet.write_dataframe("B2", frame)
    pending = _number_and_format(sheet.cell("C4"))
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == (7, "0.000")
    assert_package_relationships(data)
    assert _xml_values_formats_and_bold(data) == {"C4": ("7", "0.000", False)}
    for current in sheet, restored:
        assert _number_and_format(current.cell("C4")) == (7, "0.000")
        assert current.cell("B2").type is ruxcel.CellType.EMPTY
        assert current.cell("C3").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("duplicate", [False, True], ids=["unique", "duplicate"])
def test_pandas_arrow_overflow_preserves_valid_scalar(duplicate: bool) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    columns = ["v", "v" if duplicate else "w"]
    frame = pandas.DataFrame([[10**25, 1]], dtype=object, columns=columns)
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")

    # Act
    sheet.write("B2", number=10**25)
    with pytest.raises(ValueError, match=r"^write_dataframe: Report!B2: .*Arrow") as error:
        sheet.write_dataframe("B2", frame)
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert isinstance(error.value.__cause__, OverflowError)
    assert_package_relationships(data)
    for current in sheet, restored:
        assert current.cell("B2").number == 1e25
        assert current.cell("C2").type is ruxcel.CellType.EMPTY
        assert current.cell("B3").type is ruxcel.CellType.EMPTY


@pytest.mark.parametrize("opened", [False, True], ids=["new", "opened"])
@pytest.mark.parametrize("duplicate", [False, True], ids=["unique", "duplicate"])
def test_pandas_numeric_values_and_missing_cells_round_trip(opened: bool, duplicate: bool) -> None:
    # Arrange
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    moment = datetime.combine(date(2026, 2, 1), time(1, 15))
    frame = pandas.DataFrame(
        {
            "integer": pandas.Series([999_999_999_999_999, None], dtype=object),
            "decimal": pandas.Series([Decimal("23.50"), pandas.NA], dtype=object),
            "date": pandas.Series([moment, pandas.NaT], dtype=object),
            "nullable": pandas.Series([0.1, None], dtype="Float32"),
            "category": pandas.Series([Decimal("1.125"), None], dtype="category"),
            "text": pandas.Series(["007", None], dtype="string"),
            "flag": pandas.Series([True, None], dtype=object),
            "float": pandas.Series([0.1, 0.125], dtype="float32"),
        }
    )
    if duplicate:
        frame.columns = ["v"] * len(frame.columns)
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.write("D3", number=7, style=ruxcel.Style(number_format="0.000"))
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
        sheet = workbook.worksheet("Report")

    # Act
    sheet.write_dataframe("A1", frame)
    workbook.commit()
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert_package_relationships(data)
    cells = _xml_values_formats_and_bold(data)
    assert cells["D3"] == (None, "0.000", False)
    assert cells["A2"][0] == "999999999999999"
    for current in sheet, restored:
        assert current.cell("A2").number == 999_999_999_999_999
        assert current.cell("B2").number == 23.5
        assert current.cell("C2").datetime == moment
        assert current.cell("D2").number == current.cell("H2").number == 0.1
        assert current.cell("E2").number == 1.125
        assert current.cell("F2").value == "007"
        assert current.cell("G2").boolean is True
        assert current.cell("H3").number == 0.125
        for column in "ABCDEFG":
            assert current.cell(f"{column}3").type is ruxcel.CellType.EMPTY
        assert current.cell("D3").style.number_format == "0.000"


def test_worksheet_rejects_dataframe_values_that_lose_excel_precision() -> None:
    # Arrange
    pyarrow = pytest.importorskip("pyarrow")
    pandas = pytest.importorskip("pandas")
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    values = [
        pyarrow.table({"value": [9_007_199_254_740_993]}),
        pandas.DataFrame(
            {"value": [1]},
            index=pandas.MultiIndex.from_tuples([("group", 1)]),
        ),
    ]

    # Act / Assert
    for dataframe in values:
        with pytest.raises(ValueError, match=r"write_dataframe:"):
            worksheet.write_dataframe("A1", dataframe)


@pytest.mark.parametrize(("invalid", "error"), INVALID_COLUMN_ARGUMENTS)
def test_batch_config_rejects_invalid_column_name(
    invalid: str | int, error: type[ValueError] | type[TypeError]
) -> None:
    # Arrange
    make_config: Callable[..., ruxcel.BatchConfig] = ruxcel.BatchConfig

    # Act / Assert
    with pytest.raises(error, match="BatchConfig: start_column"):
        make_config(start_column=invalid, end_column="XFD")  # pyright: ignore[reportArgumentType]  # intentional invalid call
    with pytest.raises(error, match="BatchConfig: end_column"):
        make_config(end_column=invalid)  # pyright: ignore[reportArgumentType]  # intentional invalid call


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [(None, "A", "First"), ("A", "A", "First"), ("XFD", "XFD", "Last")],
)
def test_batch_config_scans_boundary_columns(start: str | None, end: str, expected: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    report = workbook.add_worksheet("Report")
    report.write("A1", text="First")
    report.write("XFD1", text="Last")
    source = workbook.to_bytes()

    # Act
    config = ruxcel.BatchConfig(start_column=start, end_column=end)
    with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
        (batch,) = batches
    reopened = ruxcel.Workbook.open_read_bytes(source).worksheet("Report")

    # Assert
    assert_package_relationships(source)
    assert [[cell.value for cell in row] for row in batch.rows] == [[expected]]
    assert batch.rows[0][0].value == reopened.cell(f"{end}1").value


@pytest.mark.parametrize("parameter", ["start_row", "batch_size"])
@pytest.mark.parametrize(("invalid", "error"), [*INVALID_INTEGER_ARGUMENTS, (0, ValueError)])
def test_batch_config_rejects_invalid_integer(
    parameter: str, invalid: float | str | None, error: type[ValueError] | type[TypeError]
) -> None:
    # Arrange
    make_config: Callable[..., ruxcel.BatchConfig] = ruxcel.BatchConfig

    # Act / Assert
    with pytest.raises(error, match=rf"BatchConfig.*{parameter}"):
        make_config(end_column="A", **{parameter: invalid})  # pyright: ignore[reportArgumentType]  # intentional invalid call


def test_batch_config_rejects_start_row_after_last_row() -> None:
    # Act / Assert
    with pytest.raises(ValueError, match=r"BatchConfig.*start_row"):
        ruxcel.BatchConfig(start_row=1_048_577, end_column="A")


@pytest.mark.parametrize("size", [1, 1_048_577, 2 * sys.maxsize + 1])
def test_batch_config_scans_last_row(size: int) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1048576", text="Last")
    source = workbook.to_bytes()

    # Act
    config = ruxcel.BatchConfig(start_row=1_048_576, end_column="A", batch_size=size)
    with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
        (batch,) = batches
    reopened = ruxcel.Workbook.open_read_bytes(source).worksheet("Report")

    # Assert
    assert_package_relationships(source)
    assert batch.start_row == 1_048_576
    assert [[cell.value for cell in row] for row in batch.rows] == [["Last"]]
    assert batch.rows[0][0].value == reopened.cell("A1048576").value


@pytest.mark.parametrize("as_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("split", [False, True], ids=["default", "batch-size-2"])
def test_scan_batches_preserves_gaps_and_link_metadata(
    tmp_path: Path, as_path: bool, metadata: bool, split: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write("A2", text="first")
    worksheet.write("B4", link="https://example.com")
    data = workbook.to_bytes()
    source: bytes | Path = data
    if as_path:
        source = tmp_path / "report.xlsx"
        source.write_bytes(data)
    config = (
        ruxcel.BatchConfig(start_row=2, end_column="B", metadata=metadata, batch_size=2)
        if split
        else ruxcel.BatchConfig(start_row=2, end_column="B", metadata=metadata)
    )

    # Act
    with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
        result = list(batches)

    # Assert
    assert_package_relationships(data)
    assert [(batch.start_row, len(batch.rows)) for batch in result] == (
        [(2, 2), (4, 1)] if split else [(2, 3)]
    )
    rows = [row for batch in result for row in batch.rows]
    assert [[cell.value for cell in row] for row in rows] == [
        ["first", ""],
        ["", ""],
        ["", "https://example.com"],
    ]
    assert all(cell.type is ruxcel.CellType.EMPTY for cell in rows[1])
    if metadata:
        assert rows[2][1].type is ruxcel.CellType.LINK
        assert rows[2][1].link.url == "https://example.com"
    else:
        assert rows[2][1].type is ruxcel.CellType.TEXT


def test_scan_batches_resolves_shared_anchor_outside_selected_columns() -> None:
    source = ruxcel.Workbook.new()
    worksheet = source.add_worksheet("Report")
    worksheet.write("A1", formula="=C1")
    worksheet.write("B1", formula="=D1")
    worksheet.write("B2", text="tail")
    shared = replace_sheet_xml(
        source.to_bytes(),
        lambda xml: xml.replace("<f>C1</f>", '<f t="shared" ref="A1:B1" si="0">C1</f>').replace(
            "<f>D1</f>", '<f t="shared" si="0"/>'
        ),
    )

    with ruxcel.scan_batches(
        shared,
        sheet="Report",
        config=ruxcel.BatchConfig(start_column="B", end_column="B", batch_size=1),
    ) as batches:
        selected = list(batches)
    with ruxcel.scan_batches(
        shared, sheet="Report", config=ruxcel.BatchConfig(end_column="B")
    ) as batches:
        complete = list(batches)

    assert len(selected) == 2
    assert [batch.start_row for batch in selected] == [1, 2]
    assert [len(batch.rows[0]) for batch in selected] == [1, 1]
    assert selected[0].rows[0][0].formula == "=D1"
    assert selected[1].rows[0][0].value == "tail"
    assert complete[0].rows[0][0].formula == "=C1"
    assert complete[0].rows[0][1].formula == "=D1"


@pytest.mark.parametrize("from_path", [False, True], ids=["bytes", "path"])
@pytest.mark.parametrize("metadata", [False, True])
def test_scan_batches_distinguishes_empty_formula_cache(
    tmp_path: Path,
    from_path: bool,
    metadata: bool,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    xml = (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
        '<sheetData><row r="1">'
        '<c r="A1" t="str"><f>""</f></c>'
        '<c r="B1" t="str"><f>""</f><v></v></c>'
        '<c r="C1"><f>1-1</f><v>0</v></c>'
        '<c r="D1" t="b"><f>FALSE()</f><v>0</v></c>'
        '<c r="E1" t="str"><f t="shared" ref="E1:G1" si="0">J1</f><v/></c>'
        '<c r="F1" t="str"><f t="shared" si="0"/></c>'
        '<c r="G1" t="str"><f t="shared" si="0"/><v/></c>'
        '<c r="H1"><f>1+2</f><v/></c>'
        '<c r="I1"><f>1+2</f><v></v></c>'
        "</row></sheetData></worksheet>"
    )
    data = replace_sheet_xml(workbook.to_bytes(), lambda _: xml)
    path = tmp_path / "report.xlsx"
    if from_path:
        path.write_bytes(data)
    source = path if from_path else data
    config = ruxcel.BatchConfig(end_column="I", metadata=metadata)

    # Act
    original = (
        ruxcel.Workbook.open_read(path) if from_path else ruxcel.Workbook.open_read_bytes(data)
    )
    with ruxcel.scan_batches(source, sheet="Report", config=config) as batches:
        row = next(batches).rows[0]

    # Assert
    assert_package_relationships(data)
    sheet = original.worksheet("Report")
    expected = [
        ("A1", None, None),
        ("B1", "", ""),
        ("C1", 0.0, "0"),
        ("D1", False, "0"),
        ("E1", "", ""),
        ("F1", None, None),
        ("G1", "", ""),
        ("H1", "", ""),
        ("I1", "", ""),
    ]
    for cell, (address, value, text) in zip(row, expected, strict=True):
        formula = sheet.cell(address).formula
        assert cell.formula == formula.expression
        assert type(formula.cached_value) is type(value)
        assert formula.cached_value == value
        assert cell.has_cached_value is formula.has_cached_value is (text is not None)
        if text is None:
            with pytest.raises(TypeError):
                _ = cell.cached_value
        else:
            assert cell.cached_value == text


def test_scan_batches_reads_formula_and_closes_early() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.write("A1", formula=ruxcel.Formula("=1+1", 2))
    worksheet.write("A3", text="last")
    config = ruxcel.BatchConfig(end_column="A", batch_size=1)

    # Act
    with ruxcel.scan_batches(workbook.to_bytes(), sheet="Report", config=config) as batches:
        formula = next(batches).rows[0][0]

    # Assert
    assert formula.type is ruxcel.CellType.FORMULA
    assert formula.formula == "=1+1"
    assert formula.has_cached_value
    assert formula.cached_value == "2"
    with pytest.raises(TypeError):
        formula.value = "changed"  # type: ignore[misc]  # BatchCell is immutable


@pytest.fixture(params=["bytes", "path"])
def two_batch_sources(
    request: pytest.FixtureRequest, tmp_path: Path
) -> tuple[bytes | Path, bytes | Path]:
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Data")
    sheet.write("A1", text="first")
    sheet.write("A2", text="second")
    data = workbook.to_bytes()
    assert_package_relationships(data)
    invalid = replace_sheet_xml(
        data,
        lambda xml: xml.replace('<c r="A2" t="s"><v>1</v></c>', '<c r="A2" t="s"><v>99</v></c>'),
    )
    if request.param == "path":
        valid_path = tmp_path / "valid.xlsx"
        invalid_path = tmp_path / "invalid.xlsx"
        valid_path.write_bytes(data)
        invalid_path.write_bytes(invalid)
        return valid_path, invalid_path
    return data, invalid


@pytest.mark.parametrize("metadata", [False, True])
@pytest.mark.parametrize("late_error", [False, True], ids=["data", "error"])
def test_scan_batches_closed_iterator(
    two_batch_sources: tuple[bytes | Path, bytes | Path], metadata: bool, late_error: bool
) -> None:
    # Arrange
    data, invalid = two_batch_sources
    source = invalid if late_error else data
    config = ruxcel.BatchConfig(end_column="A", batch_size=1, metadata=metadata)

    # Act
    with ruxcel.scan_batches(source, sheet="Data", config=config) as batches:
        first = next(batches)
        reopened = (
            ruxcel.Workbook.open_read(data)
            if isinstance(data, Path)
            else ruxcel.Workbook.open_read_bytes(data)
        )
        batches.close()
        after_close = next(batches, None)
        batches.close()
        after_second_close = next(batches, None)
    with ruxcel.scan_batches(source, sheet="Data", config=config) as context:
        first_in_context = next(context)

    # Assert
    assert first.rows[0][0].value == first_in_context.rows[0][0].value == "first"
    assert first.rows[0][0].value == reopened.worksheet("Data").cell("A1").value
    assert after_close is None
    assert after_second_close is None
    assert next(context, None) is None


@pytest.mark.parametrize("metadata", [False, True])
def test_scan_batches_open_iterator_reports_late_error(
    two_batch_sources: tuple[bytes | Path, bytes | Path], metadata: bool
) -> None:
    # Arrange
    data, invalid = two_batch_sources
    config = ruxcel.BatchConfig(end_column="A", batch_size=1, metadata=metadata)

    # Act
    with ruxcel.scan_batches(data, sheet="Data", config=config) as batches:
        values = [batch.rows[0][0].value for batch in batches]
    with ruxcel.scan_batches(invalid, sheet="Data", config=config) as damaged:
        first = next(damaged)

        # Act / Assert
        with pytest.raises(ValueError, match=r"^scan_batches: .*Data!A2.*shared string index"):
            next(damaged)

    # Assert
    assert values == ["first", "second"]
    assert first.rows[0][0].value == "first"


def test_scan_batches_reads_date_systems() -> None:
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    source_datetime = datetime(1904, 1, 2, 12, tzinfo=UTC)
    worksheet.write("A1", date=date(1904, 1, 2))
    worksheet.write("A2", datetime=source_datetime)
    fixture = _with_date_1904(workbook.to_bytes())

    with ruxcel.scan_batches(
        fixture, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
    ) as batches:
        cells = next(batches).rows

    assert cells[0][0].date == date(1904, 1, 2)
    assert cells[1][0].datetime == source_datetime.replace(tzinfo=None)

    default_system = ruxcel.Workbook.new()
    default_system.add_worksheet("Report").write("A1", date=date(1900, 3, 1))
    serial_60 = replace_sheet_xml(
        default_system.to_bytes(), lambda xml: xml.replace("<v>61</v>", "<v>60</v>")
    )
    with ruxcel.scan_batches(
        serial_60, sheet="Report", config=ruxcel.BatchConfig(end_column="A")
    ) as batches:
        cell = next(batches).rows[0][0]

    assert cell.type is ruxcel.CellType.NUMBER
    assert cell.number == 60


@pytest.mark.parametrize(
    ("dtype", "expected_value", "expected_type"),
    [
        ("bool", True, ruxcel.CellType.BOOLEAN),
        ("int32", 1, ruxcel.CellType.NUMBER),
        ("uint32", 1, ruxcel.CellType.NUMBER),
        ("float32", 1.5, ruxcel.CellType.NUMBER),
        ("float64", 1.5, ruxcel.CellType.NUMBER),
    ],
)
def test_worksheet_writes_numpy_matrix_scalars(
    dtype: str,
    expected_value: bool | float,
    expected_type: ruxcel.CellType,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    values = numpy.array([[expected_value]], dtype=dtype)

    # Act
    worksheet.write_matrix("A1", values)
    actual_cell = (
        ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report").cell("A1")
    )

    # Assert
    assert actual_cell.type is expected_type
    if expected_type is ruxcel.CellType.BOOLEAN:
        assert actual_cell.boolean is expected_value
    else:
        assert actual_cell.number == expected_value


@pytest.mark.parametrize(
    "values",
    [
        numpy.array([[object()]], dtype=object),
        numpy.array([["text"]]),
        numpy.array([["2026-09-10"]], dtype="datetime64[D]"),
        numpy.array([[1]], dtype="timedelta64[D]"),
        numpy.arange(4, dtype="int32").reshape(2, 2)[:, ::-1],
        numpy.array([[1]], dtype=">i4"),
    ],
    ids=[
        "object",
        "string",
        "datetime64",
        "timedelta64",
        "non_contiguous",
        "big_endian",
    ],
)
def test_worksheet_rejects_unsupported_numpy_buffers(values: Any) -> None:
    # Arrange
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"buffer"):
        worksheet.write_matrix("A1", values)


def test_range_fill_and_style_operations_preserve_order() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    values = worksheet.range("A1:B2")

    # Act
    values.fill(1)
    values.set_style(ruxcel.Style(number_format="0.00"))
    worksheet.range("B1:B2").patch_style(ruxcel.Style(number_format="0.000"))
    workbook.commit()

    # Assert
    assert worksheet.cell("A1").number == 1
    assert worksheet.cell("B2").number == 1
    assert worksheet.cell("A1").style.number_format == "0.00"
    assert worksheet.cell("B1").style.number_format == "0.000"
    worksheet.fill_range("C1:C2", 2)
    assert worksheet.cell("C2").number == 2


def _number_and_format(cell: ruxcel.Cell) -> tuple[float, str | None]:
    return cell.number, cell.style.number_format


def _xml_values_formats_and_bold(
    data: bytes, sheet: int = 1
) -> dict[str, tuple[str | None, str | None, bool]]:
    with ZipFile(BytesIO(data)) as archive:
        styles = ElementTree.fromstring(archive.read("xl/styles.xml"))
        xml = ElementTree.fromstring(archive.read(f"xl/worksheets/sheet{sheet}.xml"))
    codes = {
        fmt.attrib["numFmtId"]: fmt.attrib["formatCode"] for fmt in styles.findall(".//{*}numFmt")
    }
    formats = styles.findall("{*}cellXfs/{*}xf")
    fonts = styles.findall("{*}fonts/{*}font")
    cells: dict[str, tuple[str | None, str | None, bool]] = {}
    for cell in xml.findall(".//{*}c"):
        style = formats[int(cell.get("s", "0"))]
        font = fonts[int(style.get("fontId", "0"))]
        bold = font.find("{*}b")
        cells[cell.attrib["r"]] = (
            cell.findtext("{*}v"),
            codes.get(style.get("numFmtId", "0")),
            bold is not None and bold.get("val", "1") in ("1", "true"),
        )
    return cells


@pytest.mark.parametrize(
    "order",
    [("C1", "B1", "A1"), ("A1", "B1", "C1"), ("B1", "A1", "C1"), ()],
    ids=["right-first", "left-first", "overlap-first", "no-read"],
)
@pytest.mark.parametrize("commit", [False, True])
def test_overlapping_fills_preserve_last_write_and_style(
    order: tuple[str, ...], commit: bool
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    expected = {"A1": (1, "0.000"), "B1": (2, "0.0000"), "C1": (2, "0.0000")}

    # Act
    sheet.range("A1:B1").fill(1)
    sheet.range("B1:C1").fill(2)
    numbers = {address: sheet.cell(address).number for address in order}
    sheet.range("A1:B1").set_style(ruxcel.Style(number_format="0.000"))
    sheet.range("B1:C1").set_style(ruxcel.Style(number_format="0.0000"))
    pending = {address: _number_and_format(sheet.cell(address)) for address in order}
    committed = None
    if commit:
        workbook.commit()
        committed = {address: _number_and_format(sheet.cell(address)) for address in expected}
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    if order:
        assert numbers == {"A1": 1, "B1": 2, "C1": 2}
        assert pending == expected
    if commit:
        assert committed == expected
    assert {address: _number_and_format(restored.cell(address)) for address in expected} == expected
    assert _xml_values_formats_and_bold(data) == {
        address: (str(value), code, False) for address, (value, code) in expected.items()
    }


@pytest.mark.parametrize("read_above", [False, True])
def test_add_table_inherits_overlapping_styles_across_the_inserted_row(read_above: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    sheet.range("A1:B2").fill(7)
    sheet.range("A1:B2").set_style(ruxcel.Style(number_format="0.0000"))
    sheet.range("B1:B2").patch_style(ruxcel.Style(number_format="0.00000"))
    expected = (5, "0.00000")

    # Act
    if read_above:
        sheet.cell("B1")
    workbook.commit()
    sheet.add_table("A2:A2", ruxcel.TableSpec(headers=["Count"], name="Stats"))
    sheet.range("B2:B2").fill(5)
    pending = _number_and_format(sheet.cell("B2"))
    pending_header = sheet.cell("A2").style.number_format
    workbook.commit()
    committed = _number_and_format(sheet.cell("B2"))
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == committed == expected
    assert _number_and_format(restored.cell("B2")) == expected
    assert restored.cell("A2").value == "Count"
    assert pending_header == sheet.cell("A2").style.number_format == "0.0000"
    assert restored.cell("A2").style.number_format == "0.0000"
    cells = _xml_values_formats_and_bold(data)
    assert cells["A2"][1:] == ("0.0000", False)
    assert cells["B2"] == ("5", "0.00000", False)


def test_reading_middle_of_overlapping_ranges_preserves_neighboring_styles() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    sheet = workbook.add_worksheet("Report")
    expected = {
        "A": (1, "0.000"),
        "B": (2, "0.0000"),
        "C": (3, "0.0000"),
        "D": (4, "0.00000"),
        "E": (4, "0.00000"),
        "F": (4, "0.00000"),
        "H": (8, "0.0"),
    }

    # Act
    sheet.write_matrix("A1", [[1, 1], [1, 1], [1, 1]])
    sheet.range("B1:C3").fill(2)
    sheet.range("A1:B3").set_style(ruxcel.Style(number_format="0.000"))
    sheet.write_matrix("C1", [[3, 3], [3, 3], [3, 3]])
    sheet.range("B1:C3").set_style(ruxcel.Style(number_format="0.0000"))
    sheet.range("C1:D3").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    sheet.range("D1:F3").fill(4)
    sheet.range("D1:F3").patch_style(ruxcel.Style(number_format="0.00000"))
    sheet.range("H1:H3").fill(8)
    sheet.range("H1:H3").set_style(ruxcel.Style(number_format="0.0"))
    pending = {col: _number_and_format(sheet.cell(f"{col}2")) for col in "EDCBAFH"}
    data = workbook.to_bytes()
    restored = ruxcel.Workbook.open_read_bytes(data).worksheet("Report")

    # Assert
    assert pending == expected
    xml_cells = _xml_values_formats_and_bold(data)
    for row in (1, 2, 3):
        for col, value in expected.items():
            address = f"{col}{row}"
            cell = restored.cell(address)
            assert _number_and_format(cell) == value
            font = cell.style.font
            assert bool(font and font.bold) == (col in "CD")
            assert xml_cells[address] == (str(value[0]), value[1], col in "CD")


def test_range_style_blocks_preserve_overlapping_order_before_and_after_commit() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")
    worksheet.fill_range("A1:C2", 1)
    expected_number_formats = ("0.00", "0.000", "0.000")

    # Act
    worksheet.range("A1:B2").set_style(ruxcel.Style(number_format="0.00"))
    worksheet.range("B1:C2").set_style(ruxcel.Style(number_format="0.000"))
    worksheet.range("B1:B2").patch_style(ruxcel.Style(font=ruxcel.Font(bold=True)))
    actual_pending_formats = tuple(
        worksheet.cell(address).style.number_format for address in ("A1", "B1", "C1")
    )
    pending_font = worksheet.cell("B1").style.font
    actual_pending_bold = pending_font is not None and pending_font.bold
    workbook.commit()
    reloaded = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")
    actual_reloaded_formats = tuple(
        reloaded.cell(address).style.number_format for address in ("A1", "B1", "C1")
    )
    reloaded_font = reloaded.cell("B1").style.font
    actual_reloaded_bold = reloaded_font is not None and reloaded_font.bold

    # Assert
    assert actual_pending_formats == expected_number_formats
    assert actual_pending_bold is True
    assert reloaded.cell("A1").number == 1
    assert actual_reloaded_formats == expected_number_formats
    assert actual_reloaded_bold is True


def test_range_fill_rejects_ranges_over_materialization_limit() -> None:
    # Arrange
    worksheet = ruxcel.Workbook.new().add_worksheet("Report")
    worksheet.write("A1", formula=ruxcel.Formula("=1", "original"))

    # Act / Assert
    with pytest.raises(
        ValueError,
        match=r"^Range\.fill: range exceeds 1000000-cell limit$",
    ):
        worksheet.range("A1:A1000001").fill(1)
    with pytest.raises(ValueError, match="1000000-cell limit"):
        worksheet.fill_range("A1:A1000001", value=ruxcel.Formula("=2", 2))
    assert worksheet.cell("A1").formula.cached_value == "original"


def test_workbook_serializes_to_bytes() -> None:
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")

    result = workbook.to_bytes()

    assert type(result) is bytes
    assert result


def test_workbook_opens_read_only_from_bytes() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    source = workbook.add_worksheet("Report")
    source.write("A1", text="source")
    source.write_matrix(
        "A3",
        [["Name"], ["Ada"]],
        table=ruxcel.TableSpec(header_first_row=True, name="People"),
    )

    # Act
    read_workbook = ruxcel.Workbook.open_read_bytes(workbook.to_bytes())
    worksheet = read_workbook.worksheet("Report")

    # Assert
    assert type(read_workbook) is ruxcel.ReadWorkbook
    assert type(worksheet) is ruxcel.Worksheet
    assert worksheet.name == "Report"
    assert not hasattr(read_workbook, "add_worksheet")
    assert not hasattr(read_workbook, "save")
    assert worksheet.cell("A1").value == "source"

    # Act / Assert
    with pytest.raises(TypeError, match="read-only workbook"):
        worksheet.write("A1", text="unexpected")
    with pytest.raises(TypeError, match="read-only workbook"):
        worksheet.range("A1:A2").clear()
    with pytest.raises(TypeError, match="read-only workbook"):
        worksheet.cell("A1").clear()
    table = worksheet.table("People")
    with pytest.raises(TypeError, match="read-only workbook"):
        table.apply_spec(table.spec)
    assert worksheet.cell("A1").value == "source"
    assert table.name == "People"
    with pytest.raises(ValueError, match="worksheet: worksheet not found: Missing"):
        read_workbook.worksheet("Missing")


def test_workbook_opens_read_only_from_path(tmp_path: Path) -> None:
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    path = tmp_path / "report.xlsx"
    workbook.save(path)

    read_workbook = ruxcel.Workbook.open_read(path)

    assert type(read_workbook) is ruxcel.ReadWorkbook


def test_workbook_save_rejects_wrong_path_type() -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")

    # Act / Assert
    with pytest.raises(TypeError, match=r"save.*path"):
        workbook.save(42)  # type: ignore[arg-type]  # intentional invalid path


@pytest.mark.parametrize("path", ["", "report\x00.xlsx"], ids=["empty", "nul"])
def test_workbook_save_rejects_invalid_path(path: str) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")

    # Act / Assert
    with pytest.raises(ValueError, match=r"save.*path"):
        workbook.save(path)


@pytest.mark.parametrize("error", [ValueError, OSError])
def test_workbook_save_reports_path_conversion_errors(
    error: type[ValueError] | type[OSError],
) -> None:
    # Arrange
    class UnavailablePath:
        def __fspath__(self) -> str:
            raise error("unavailable")

    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")

    # Act / Assert
    with pytest.raises(error, match=r"^save:.*path.*unavailable") as failure:
        workbook.save(UnavailablePath())

    # Assert
    assert isinstance(failure.value.__cause__, error)


@pytest.mark.parametrize("mode", ["new", "edited", "appended"])
@pytest.mark.parametrize("batch", [False, True], ids=["scalar", "batch"])
@pytest.mark.parametrize(
    "value",
    [
        "x" * 32_768,
        ruxcel.Link("https://example.com", "x" * 32_768),
        ruxcel.Link("https://example.com/".ljust(2_081, "a"), "x"),
        ruxcel.Link("#".ljust(2_081, "A"), "jump"),
        ruxcel.Link("#Report!A1\x00", "jump"),
        ruxcel.Link("#Report!A1\x01", "jump"),
        ruxcel.Link("#Report!A1\ufffe", "jump"),
        ruxcel.Link("#Report!A1\uffff", "jump"),
    ],
    ids=["text", "label", "url", "internal", "nul", "control", "fffe", "ffff"],
)
def test_workbook_save_invalid_cell_preserves_target(
    tmp_path: Path,
    mode: Literal["new", "edited", "appended"],
    batch: bool,
    value: str | ruxcel.Link,
) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Source" if mode == "appended" else "Report").write(
        "B2", text="original"
    )
    path = tmp_path / "report.xlsx"
    original = workbook.to_bytes()
    path.write_bytes(original)
    if mode != "new":
        workbook = ruxcel.Workbook.open_edit_bytes(original)
    sheet = workbook.add_worksheet("Report") if mode == "appended" else workbook.worksheet("Report")
    if batch:
        sheet.write_matrix("B2", [[value]])
    elif isinstance(value, str):
        sheet.write("B2", text=value)
    else:
        sheet.write("B2", link=value)

    # Act / Assert
    with pytest.raises(ValueError, match=r"^to_bytes:.*Report!B2"):
        workbook.to_bytes()
    with pytest.raises(ValueError, match=r"^save:.*Report!B2") as error:
        workbook.save(path)

    # Assert
    assert str(path) in str(error.value)
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]
    assert sheet.cell("B2").value == (value if isinstance(value, str) else value.url)


def _long_cell_text(length: int) -> str:
    # Vary multibyte characters to stay below the default ZIP compression ratio.
    return "".join(chr(0x4E00 + i % 20_000) for i in range(length))


@pytest.mark.parametrize("opened", [False, True])
def test_workbook_save_cell_length_limits(tmp_path: Path, opened: bool) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("B2", text="original")
    if opened:
        workbook = ruxcel.Workbook.open_edit_bytes(workbook.to_bytes())
    sheet = workbook.worksheet("Report")
    text = _long_cell_text(32_767)
    url = "https://example.com/".ljust(2_080, "a")
    fragment = "a" * 2_080
    internal = "#".ljust(2_080, "É")
    sheet.write("B2", text=text)
    sheet.write("C2", link=ruxcel.Link(url, text))
    sheet.write("D2", link=ruxcel.Link("https://example.org/#" + fragment, "jump"))
    sheet.write("E2", link=internal)
    path = tmp_path / "report.xlsx"

    # Act
    data = workbook.to_bytes()
    workbook.save(path)

    # Assert
    for package in (data, path.read_bytes()):
        restored = ruxcel.Workbook.open_read_bytes(package).worksheet("Report")
        assert restored.cell("B2").value == text
        assert restored.cell("C2").link.url == url
        assert restored.cell("C2").link.display_text == text
        assert restored.cell("E2").link.url == internal
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            xml = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
            rels = ElementTree.fromstring(archive.read("xl/worksheets/_rels/sheet1.xml.rels"))
            targets = {item.attrib["Id"]: item.attrib["Target"] for item in rels}
            assert url in targets.values()
            link = xml.find(".//{*}hyperlink[@ref='D2']")
            assert link is not None
            id_attribute = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            target = targets[link.attrib[id_attribute]]
            if "location" in link.attrib:
                target += "#" + link.attrib["location"]
            assert target == "https://example.org/#" + fragment
            internal_link = xml.find(".//{*}hyperlink[@ref='E2']")
            assert internal_link is not None
            assert internal_link.get("location") == internal
            assert id_attribute not in internal_link.attrib
            for address in ("B2", "C2"):
                cell = xml.find(f".//{{*}}c[@r='{address}']")
                assert cell is not None
                if cell.get("t") == "s":
                    strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
                    index = cell.findtext("{*}v")
                    assert index is not None
                    assert strings[int(index)].findtext("{*}t") == text
                else:
                    assert cell.findtext("{*}is/{*}t") == text


def test_workbook_save_preserves_unchanged_source_text() -> None:
    # Arrange
    source = ruxcel.Workbook.new()
    source.add_worksheet("Report").write("B2", text="original")
    original = _long_cell_text(32_768)
    data = replace_zip_part(
        source.to_bytes(), "xl/sharedStrings.xml", lambda xml: xml.replace("original", original)
    )
    workbook = ruxcel.Workbook.open_edit_bytes(data)
    workbook.worksheet("Report").write("C2", link=ruxcel.Link("#Report!B2", "jump"))

    # Act
    restored = ruxcel.Workbook.open_read_bytes(workbook.to_bytes()).worksheet("Report")

    # Assert
    assert restored.cell("B2").value == original
    assert restored.cell("C2").link.url == "#Report!B2"


def test_workbook_save_missing_parent(tmp_path: Path) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    path = tmp_path / "missing" / "report.xlsx"

    # Act / Assert
    with pytest.raises(OSError, match=r"^save:") as error:
        workbook.save(path)

    # Assert
    assert str(path) in str(error.value)
    assert not path.parent.exists()


@pytest.mark.skipif(os.name != "posix", reason="Non-UTF-8 file names require Unix")
@pytest.mark.parametrize("filename", [b"\xfe.xlsx", b"\xff.xlsx"])
def test_workbook_save_distinguishes_non_utf8_paths(tmp_path: Path, filename: bytes) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    path = tmp_path / "missing" / os.fsdecode(filename)

    # Act / Assert
    with pytest.raises(OSError, match=r"^save:") as error:
        workbook.save(path)

    # Assert
    assert str(path.parent) in str(error.value)
    assert filename.decode("ascii", "backslashreplace") in str(error.value).lower()


@pytest.mark.skipif(sys.platform == "win32", reason="RLIMIT_FSIZE requires Unix")
def test_workbook_save_preserves_target_on_write_failure(tmp_path: Path) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("A1", text="original")
    original = workbook.to_bytes()
    path = tmp_path / "report.xlsx"
    path.write_bytes(original)
    # Restrict only the child so the temporary file fails after one byte.
    script = """
import resource
import signal

workbook = ruxcel.Workbook.open_edit(sys.argv[1])
workbook.worksheet("Report").write("A1", text="updated")
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
resource.setrlimit(resource.RLIMIT_FSIZE, (1, 1))
try:
    workbook.save(sys.argv[1])
except OSError as error:
    print(error)
"""

    # Act
    result = subprocess.run(
        _isolated_ruxcel_command(script, str(path)),
        cwd=tmp_path,
        env={},
        capture_output=True,
        text=True,
        check=True,
    )

    # Assert
    assert result.stdout.startswith("save:")
    assert str(path) in result.stdout
    assert path.read_bytes() == original
    assert list(tmp_path.iterdir()) == [path]


def test_workbook_save_cleans_up_after_failed_replacement(tmp_path: Path) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")
    target = tmp_path / "report.xlsx"
    target.mkdir()

    # Act / Assert
    with pytest.raises(OSError, match=r"^save:") as error:
        workbook.save(target)

    # Assert
    assert str(target) in str(error.value)
    assert target.is_dir()
    assert list(tmp_path.iterdir()) == [target]


def test_workbook_saves_to_path(tmp_path: Path) -> None:
    # Arrange
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report").write("C3", number=42)
    path = tmp_path / "report.xlsx"

    # Act
    data = workbook.to_bytes()
    workbook.save(str(path))
    first = path.read_bytes()
    workbook.save(path)
    reopened = ruxcel.Workbook.open_read(path)

    # Assert
    assert reopened.worksheet("Report").cell("C3").number == 42
    assert list(tmp_path.iterdir()) == [path]
    for package in (data, first, path.read_bytes()):
        assert ruxcel.Workbook.open_read_bytes(package).worksheet("Report").cell("C3").number == 42
        assert_package_relationships(package)
        with ZipFile(BytesIO(package)) as archive:
            assert archive.testzip() is None
            sheet = ElementTree.fromstring(archive.read("xl/worksheets/sheet1.xml"))
        assert sheet.findtext(".//{*}c[@r='C3']/{*}v") == "42"


@pytest.mark.parametrize(
    ("axis", "value"),
    [
        (axis, value)
        for axis, limit in (("xSplit", "16384"), ("ySplit", "1048576"))
        for value in ("invalid", "NaN", "-1", "1.5", "1e80", limit)
    ],
)
@pytest.mark.parametrize("state", ["frozen", "frozenSplit"])
def test_invalid_frozen_split(axis: str, value: str, state: str) -> None:
    book = ruxcel.Workbook.new()
    book.add_worksheet("Report").freeze_panes(1, 1)
    data = replace_sheet_xml(
        book.to_bytes(),
        lambda xml: xml.replace(f'{axis}="1"', f'{axis}="{value}"').replace(
            'state="frozen"', f'state="{state}"'
        ),
    )
    with pytest.raises(OSError, match=f"invalid frozen pane {axis}"):
        ruxcel.Workbook.open_edit_bytes(data)


def test_integral_frozen_split() -> None:
    book = ruxcel.Workbook.new()
    book.add_worksheet("Report").freeze_panes(1, 0)
    data = replace_sheet_xml(
        book.to_bytes(), lambda xml: xml.replace('ySplit="1"', 'ySplit=" 1.0 "')
    )
    assert ruxcel.Workbook.open_read_bytes(data).worksheet("Report").frozen_panes() == (1, 0)
