# Concepts

## Choose a workbook

- To **create** a workbook, call [Workbook.new](api.md#ruxcel.Workbook.new).
  It starts empty. Add a worksheet and keep the object returned by
  `add_worksheet`.
- To **read** an existing XLSX, use `Workbook.open_read` for a path or
  `Workbook.open_read_bytes` for bytes. The resulting
  [ReadWorkbook](api.md#ruxcel.ReadWorkbook) only supports reading.
- To **edit**, use `Workbook.open_edit` or `Workbook.open_edit_bytes`. Both
  return a mutable [Workbook](api.md#ruxcel.Workbook).
- To **reuse a layout**, [compile a template](guides/templates.md).
  Compilation takes a snapshot. Later changes to the source workbook leave
  the template intact, and each render produces a separate workbook.

Select an existing worksheet by name with `workbook.worksheet("Stock")`.
Ruxcel has no implicit active sheet. On a worksheet, `cell("B2")` selects
one cell and `range("B2:C4")` selects a rectangle including both corners.

## Write speed and memory use

Ruxcel prioritizes fast XLSX creation while keeping the workbook editable.
After `write_matrix`, you can read or change an earlier row, even after
calling `to_bytes()`. A later edit leaves the bytes you already received
intact.

Writing in batches lets you prepare fewer input rows at a time. Ruxcel
still keeps the workbook in memory, so memory use grows with the data.
For large worksheets, peak memory can exceed that of a streaming writer
that discards earlier rows. When estimating how much memory you need,
include any Python input you keep, the workbook and the output bytes.

## Cell values

[Worksheet.write](api.md#ruxcel.Worksheet.write) takes exactly one value
keyword. For example, use `text="0012"` for a product code and `number=12`
for a quantity. Keep identifiers with leading zeros or more than 15
significant digits as text.

When [reading](guides/read.md), `cell.value` always gives you a string.
Check `cell.type` before using a typed property such as `cell.number`,
`cell.boolean` or `cell.date`. A mismatched property raises `TypeError`.

- **Blank cells** have type `CellType.EMPTY`. Both a blank and an empty text
  cell return `""` from `value`. Write `blank=True` to remove a value and
  keep its formatting. Use `cell.clear()` to remove the direct style too.
  Clearing a cell in a merged range also unmerges it.
- **Dates and times** use Excel numbers and number formats. Use `date=` or
  `datetime=` when writing them. Ruxcel treats naive datetimes as UTC and
  converts timestamps to the workbook timezone (UTC by default). Excel
  stores the result without timezone information.
- **Formulas** expose their expression through `cell.formula.expression`.
  Ruxcel does not evaluate formulas. A cached result may be absent or out
  of date, so recalculate in Excel before relying on it.

### DataFrame values

[Worksheet.write_dataframe](api.md#ruxcel.Worksheet.write_dataframe) raises
`ValueError` for numeric `NaN`. When pandas builds a column from `[1, None]`,
it may turn `None` into `NaN` in a `float64` column. Values that reach
Ruxcel as `None`, `pd.NA` or `pd.NaT` become blank cells. For a numeric
column with a blank, use `pd.Series([1, pd.NA], dtype="Float64")`.

For Arrow decimal columns, use `Decimal128` or `Decimal256` with values up
to 15 significant digits. In `Decimal32` and `Decimal64` columns, any
non-null value, including zero, raises `ValueError`. When writing without
an Excel table, a column with no rows produces just a header. A column of
nulls produces a header and blank cells.

Requesting a table for a frame with no rows raises `ValueError` before any
headers are written. To keep the headers, omit `table` when the frame is
empty. For example, with `ruxcel[arrow]` installed, use the row count to
choose whether to create a table.

```python
import pyarrow as pa
import ruxcel

workbook = ruxcel.Workbook.new()
sheet = workbook.add_worksheet("Report")
frame = pa.table({"Value": pa.array([], type=pa.int64())})
spec = ruxcel.TableSpec(header_first_row=True) if frame.num_rows else None
sheet.write_dataframe("A1", frame, table=spec)
assert sheet.cell("A1").value == "Value"
```

## Styles and tables

`cell.style` describes formatting applied directly to the cell. It excludes
visual effects from table styles and conditional formatting. Use
`patch_style` to change selected fields or `set_style` to replace the whole
direct style. See the [Create guide](guides/create.md).

Creating or shrinking a table requires at least one data row. A row of
blank cells counts. The header and totals rows are excluded. For example,
`header_first_row=True` requires at least two rows in the input range.
With explicit `headers`, `add_table` inserts a header above the supplied data.
Ruxcel raises `ValueError` before changing the workbook if no data rows remain.

An existing XLSX can contain a table with no data rows. You can save the
workbook, reapply the same specification, rename the table or change its
built-in style. These operations preserve existing totals without adding
formulas. To change the columns or totals, move the table or request a sort,
include at least one data row in the resulting range.

Inside an Excel table, edit values in the body. If a range you clear touches
the table, it must stay within the body. Use
[ExcelTable.apply_spec](api.md#ruxcel.ExcelTable.apply_spec) for changes to
headers or totals. The table's `column_formats` settings are separate from
an individual cell's direct style.

If a Pivot table uses the Excel table as its source, you can edit body
values and rename the source table. Ruxcel updates the Pivot cache when you
rename it. You cannot delete the source table with `ExcelTable.delete()`,
change its range, headers or column formats, or add or remove columns.
Changes to the table style or totals must keep the same range and columns.

## Save changes

Writes are visible immediately. Call `save(path)` to write the current
workbook to disk or `to_bytes()` to get an XLSX in memory. Both include
pending writes.

Ruxcel writes classic ZIP packages. If a part or the central directory
requires ZIP64, both methods raise `OSError`. The existing file and workbook
contents remain intact. You can reduce the output and save again. The
compressed size of the whole XLSX alone cannot predict whether it fits.

[Workbook.commit](api.md#ruxcel.Workbook.commit) applies pending changes in
memory without creating a file. After writing to any sheet, call it before
inserting rows or using [Worksheet.add_table](api.md#ruxcel.Worksheet.add_table)
to insert a header row or sort existing rows. Also call it before sorting
with [ExcelTable.apply_spec](api.md#ruxcel.ExcelTable.apply_spec). This
includes reapplying a table specification that still has `sort_by` keys,
even if you changed only the totals.

## Best-effort editing

When you [edit an existing XLSX](guides/edit.md), Ruxcel updates supported
parts of the original workbook and preserves table sort metadata. Editing
source values keeps existing Pivot tables. Ruxcel marks them for refresh
when you open the result in Excel. You cannot create a Pivot table with Ruxcel.

[Worksheet.clear](api.md#ruxcel.Worksheet.clear) removes Pivot tables on the
cleared sheet and their unused caches. It raises `ValueError` if a Pivot
table on another worksheet still uses an Excel table on the sheet you
want to clear.

Charts, drawings, slicers, ActiveX controls and external connections may
stop working after an edit. When you open a workbook for editing, Ruxcel
warns by default if it detects unsupported features. Keep the original and
inspect a saved copy in Excel, even if you saw no warning.
