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
