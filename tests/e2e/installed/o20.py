"""Public behavior shared by the O19 control and O20 candidates."""

from datetime import UTC, date, datetime, time
from io import BytesIO
from zipfile import ZipFile
from zoneinfo import ZoneInfo

import pytest

import ruxcel


@pytest.mark.parametrize("zone", ["UTC", "Europe/Paris"])
def test_calendar_snapshot_preserves_timezone_and_subclass_fields(zone: str) -> None:
    class SpecialDay(date):
        @property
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
    assert sheet.cell("B257").datetime == naive.replace(tzinfo=UTC).astimezone(local).replace(tzinfo=None)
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
        assert b'xml:space="preserve"' in xml and b"&lt;&amp;&gt;" in xml
        assert b"_x005F_x000A_" in xml and b"_x000D_" in xml
    view = ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Data")
    for start, next_col, end in (("Y", "Z", "AH"), ("ZZ", "AAA", "AAI"), ("XEU", "XEV", "XFD")):
        assert view.cell(start+"1").type == ruxcel.CellType.TEXT
        assert view.cell(next_col+"1").value == "simple!"
        assert view.cell(end+"150").value == "j-149"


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
        assert ruxcel.Workbook.open_read_bytes(book.to_bytes()).worksheet("Dates").cell("B1").datetime == expected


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
