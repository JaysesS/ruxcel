"""Public behavior shared by the O19 control and O20 candidates."""

from datetime import UTC, date, datetime, time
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
