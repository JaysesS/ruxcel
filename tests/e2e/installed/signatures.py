import inspect
from datetime import UTC, date, datetime, time
from pathlib import Path

import ruxcel


def test_installed_stub_signature() -> None:
    installed = Path(ruxcel.__file__).with_suffix(".pyi")
    assert installed.read_bytes() == (Path(__file__).parents[3] / "ruxcel.pyi").read_bytes()


def test_insert_rows_signature() -> None:
    parameters = inspect.signature(ruxcel.Worksheet.insert_rows).parameters
    assert parameters["count"].default == 1
    assert parameters["format_from"].default == "above"
    sheet = ruxcel.Workbook.new().add_worksheet("Data")
    sheet.set_row_height(1, 21)
    sheet.set_row_height(2, 32)
    sheet.insert_rows(2)
    assert [sheet.row_height(row) for row in (1, 2, 3)] == [21, 21, 32]


def test_workbook_defaults_signature() -> None:
    parameters = inspect.signature(ruxcel.WorkbookDefaults).parameters
    formats = ["General", "$#,##0.00", "0.00%", "yyyy-mm-dd", "yyyy-mm-dd hh:mm:ss", "hh:mm:ss"]
    assert list(parameters) == [
        "timezone",
        "number",
        "money",
        "percent",
        "date",
        "datetime",
        "time",
    ]
    assert [p.default for p in parameters.values()] == ["UTC", *formats]
    for defaults in (
        ruxcel.WorkbookDefaults(),
        ruxcel.WorkbookDefaults(None, None, None, None, None, None, None),
    ):
        sheet = ruxcel.Workbook.new(defaults=defaults).add_worksheet("Data")
        sheet.write("A1", number=12)
        sheet.write("A2", money=12)
        sheet.write("A3", percent=0.25)
        sheet.write("A4", date=date(2026, 12, 20))
        sheet.write("A5", datetime=datetime(2026, 12, 20, 12, tzinfo=UTC))
        sheet.write("A6", time=time(12))
        assert sheet.cell("A5").datetime == datetime(2026, 12, 20, 12)
        assert [sheet.cell(f"A{i}").style.number_format for i in range(1, 7)] == formats
