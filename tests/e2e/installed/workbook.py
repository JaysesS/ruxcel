from importlib.metadata import version

import pytest
import ruxcel


def test_workbook_creates_named_worksheet() -> None:
    assert ruxcel.__version__ == version("ruxcel")
    assert type(ruxcel.Workbook.new()) is ruxcel.Workbook

    workbook = ruxcel.Workbook.new()
    worksheet = workbook.add_worksheet("Report")

    assert type(worksheet) is ruxcel.Worksheet
    assert worksheet.name == "Report"
    with pytest.raises(ValueError):
        workbook.add_worksheet("Report")


def test_workbook_serializes_to_bytes() -> None:
    workbook = ruxcel.Workbook.new()
    workbook.add_worksheet("Report")

    result = workbook.to_bytes()

    assert type(result) is bytes
    assert result
