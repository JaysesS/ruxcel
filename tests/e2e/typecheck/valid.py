from array import array
from collections import UserDict
from datetime import UTC, date, datetime, time
from decimal import Decimal
from pathlib import Path
from types import MappingProxyType
from typing import assert_type

import pandas
import polars
import pyarrow

import ruxcel

assert_type(ruxcel.OpenOptions(warn_on_unsupported_artifacts=False), ruxcel.OpenOptions)
limits = ruxcel.LoadLimits(
    max_compressed_bytes=65_536,
    max_uncompressed_bytes=262_144,
    max_compression_ratio=10,
    max_xml_depth=16,
)
options = ruxcel.OpenOptions(warn_on_unsupported_artifacts=False, load_limits=limits)
color = ruxcel.Color.hex("#112233")
font = ruxcel.Font(bold=True, color=color)
font = ruxcel.Font(bold=ruxcel.UNSET, color=ruxcel.UNSET)
style = ruxcel.Style(
    number_format="0.00",
    font=font,
    fill=ruxcel.Fill(pattern="solid", color=color),
    border=ruxcel.Border(left=ruxcel.BorderSide(style="thin", color=color)),
    alignment=ruxcel.Alignment(horizontal="center", wrap=True),
)
assert_type(font.bold, bool | None)
assert_type(font.color, ruxcel.Color | None)
assert_type(style.number_format, str | None)
assert_type(style.font, ruxcel.Font | None)
assert_type(style.fill, ruxcel.Fill | None)
assert_type(style.border, ruxcel.Border | None)
assert_type(style.alignment, ruxcel.Alignment | None)
assert_type(style.apply(ruxcel.Style()), ruxcel.Style)
assert_type(ruxcel.Style.default(), ruxcel.Style)

workbook = ruxcel.Workbook.new(named_styles={"number": style})
assert_type(workbook, ruxcel.Workbook)
worksheet = workbook.add_worksheet("Report")
assert_type(worksheet, ruxcel.Worksheet)
assert_type(workbook.worksheet("Report"), ruxcel.Worksheet)
assert_type(worksheet.name, str)

worksheet.write("A1", text="text", style=style)
worksheet.write("A2", number=1)
worksheet.write("A3", money=1.0)
worksheet.write("A4", percent=0.5)
worksheet.write("A5", boolean=True)
worksheet.write("A6", blank=True)
worksheet.write("A7", date=date(2026, 9, 8))
worksheet.write("A8", datetime=datetime(2026, 9, 8, 12, 0, tzinfo=UTC))
worksheet.write("A9", time=time(12, 0))
worksheet.write("A10", formula="=1+1")
worksheet.write("A10", formula=ruxcel.Formula("=1+1", 2))
worksheet.write("A11", link="https://example.com")
worksheet.write("A12", error=ruxcel.ExcelError.NA)
worksheet.write("B1", money=None)
worksheet.write("B2", percent=None)
worksheet.write("B3", date=pandas.NA)
worksheet.write("B4", money=pandas.NaT)
worksheet.write_row("C1", [None, pandas.NA, pandas.NaT])
worksheet.write("D1", number=Decimal("1.5"))
worksheet.write("D2", money=Decimal("19.95"))
worksheet.write("D3", percent=Decimal("0.25"))
worksheet.write_row("E1", [Decimal("1.25")])
worksheet.write_column("E2", [Decimal("1.25")])
worksheet.write_matrix("E3", [[Decimal("1.25")]])
worksheet.fill_range("F1:F2", Decimal("1.25"))
worksheet.range("G1:G2").fill(Decimal("1.25"))

cell = worksheet.cell("A2")
assert_type(cell, ruxcel.Cell)
assert_type(cell.value, str)
assert_type(cell.type, ruxcel.CellType)
assert_type(cell.number, float)
assert_type(cell.boolean, bool)
assert_type(cell.date, date)
assert_type(cell.datetime, datetime)
assert_type(cell.link, ruxcel.Link)
assert_type(cell.error, ruxcel.ExcelError)
assert_type(cell.style, ruxcel.Style)
formula = worksheet.cell("A10").formula
assert_type(formula, ruxcel.Formula)
assert_type(formula.expression, str)
assert_type(formula.cached_value, str | int | float | bool | ruxcel.ExcelError | None)
assert_type(formula.has_cached_value, bool)
cell.set_style(style)
cell.patch_style(style)
cell.set_named_style("number")
cell.clear()

worksheet.set_named_style("A1", "number")
worksheet.set_column_width("A", 10)
worksheet.set_row_height(1, 10)
worksheet.freeze_panes(1, 1)
worksheet.insert_rows(1)
worksheet.insert_rows(row=2, count=3, format_from="below")
assert_type(worksheet.column_width("A"), float | None)
assert_type(worksheet.row_height(1), float | None)
assert_type(worksheet.frozen_panes(), tuple[int, int] | None)
worksheet.merge("A1:B1")
worksheet.unmerge("A1:B1")
worksheet.clear()

cells = worksheet.range("A1:B2")
assert_type(cells, ruxcel.Range)
cells.fill(1)
cells.merge()
cells.unmerge()
cells.set_style(style)
cells.set_named_style("number")
cells.patch_style(style)
worksheet.fill_range("C1:C2", "text")
worksheet.write_row(
    "A1",
    [
        "text",
        1,
        True,
        date(2026, 9, 21),
        datetime(2026, 9, 21, tzinfo=UTC),
        ruxcel.Formula("=1"),
        ruxcel.Link("https://example.com"),
        ruxcel.ExcelError.NA,
        None,
    ],
)
worksheet.write_column("A2", ["text", 1, True, None])
worksheet.write_matrix("B2", [["text", 1], [True, None]])
assert_type(
    worksheet.write_matrix("B2", [["text"]], table=ruxcel.TableSpec(headers=["value"])),
    ruxcel.ExcelTable,
)
buffer = memoryview(array("i", [1, 2, 3, 4])).cast("B").cast("i", shape=(2, 2))
worksheet.write_matrix("D2", buffer)
assert_type(worksheet.write_dataframe("A1", pyarrow.table({"value": [1]})), None)
assert_type(
    worksheet.write_dataframe(
        "A1", pyarrow.record_batch({"value": [1]}), table=ruxcel.TableSpec(headers=["value"])
    ),
    ruxcel.ExcelTable,
)
assert_type(worksheet.write_dataframe("A1", pandas.DataFrame({"value": [1]})), None)
assert_type(worksheet.write_dataframe("A1", polars.DataFrame({"value": [1]})), None)

config = ruxcel.BatchConfig(2, "B", end_column="C")
assert_type(
    ruxcel.BatchConfig(start_column=None, end_column="C", batch_size=10), ruxcel.BatchConfig
)
assert_type(ruxcel.LoadLimits(), ruxcel.LoadLimits)
assert_type(ruxcel.LoadLimits(65_536), ruxcel.LoadLimits)
assert_type(ruxcel.LoadLimits(65_536, 262_144, 10, 16), ruxcel.LoadLimits)
assert_type(ruxcel.LoadLimits(65_536, max_xml_depth=16), ruxcel.LoadLimits)
assert_type(
    ruxcel.scan_batches(source=b"", sheet="Report", config=config, load_limits=None),
    ruxcel.BatchScanner,
)
assert_type(
    ruxcel.scan_batches(Path("report.xlsx"), sheet="Report", config=config, load_limits=limits),
    ruxcel.BatchScanner,
)
scanner = ruxcel.scan_batches(b"", sheet="Report", config=config)
assert_type(scanner, ruxcel.BatchScanner)
scanner.close()
with ruxcel.scan_batches(Path("report.xlsx"), sheet="Report", config=config) as batches:
    assert_type(batches, ruxcel.BatchScanner)
assert_type(
    ruxcel.TableSpec(
        totals=MappingProxyType({"value": "sum"}), column_formats=UserDict({"value": "0.00"})
    ),
    ruxcel.TableSpec,
)
spec = ruxcel.TableSpec()
spec.totals = UserDict({"value": "max"})
spec.column_formats = MappingProxyType({"value": "0%"})
spec.sort_by = [ruxcel.SortKey("value")]
assert_type(ruxcel.SortKey(1).column, str | int)

styled = ruxcel.Workbook.new(named_styles=MappingProxyType({"number": style}))
template = ruxcel.Template.compile(styled)
assert_type(template.render(UserDict({"amount": 3})), ruxcel.Workbook)
assert_type(template.render(MappingProxyType({"amount": 7})), ruxcel.Workbook)

assert_type(workbook.to_bytes(), bytes)
workbook.save(Path("report.xlsx"))
workbook.commit()
assert_type(ruxcel.Workbook.open_read_bytes(workbook.to_bytes()), ruxcel.ReadWorkbook)
assert_type(ruxcel.Workbook.open_read(Path("report.xlsx")), ruxcel.ReadWorkbook)
assert_type(ruxcel.Workbook.open_read_bytes(workbook.to_bytes(), options), ruxcel.ReadWorkbook)
assert_type(ruxcel.Workbook.open_read(Path("report.xlsx"), options), ruxcel.ReadWorkbook)
assert_type(ruxcel.Workbook.open_edit_bytes(workbook.to_bytes(), options), ruxcel.Workbook)
assert_type(ruxcel.Workbook.open_edit(Path("report.xlsx"), options), ruxcel.Workbook)
assert_type(ruxcel.Workbook.open_template_bytes(workbook.to_bytes(), options), ruxcel.Template)
assert_type(ruxcel.Workbook.open_template(Path("report.xlsx"), options), ruxcel.Template)

assert_type(
    ruxcel.WorkbookDefaults(timezone=None, number=None, money=None), ruxcel.WorkbookDefaults
)
assert_type(worksheet.insert_rows(1, format_from="below"), None)
