---
title: Edit a workbook
intro: "The tickets ran from 0 to 24. That makes 25 reports. Fix the off-by-one error in B2 and save a copy. Check warnings for unsupported features."
result: "B2 now shows 25 in revised.xlsx. The original bugs.xlsx still shows 24."
api: [Workbook.open_edit, Worksheet.write, Workbook.save]
---

## Best-effort editing

When you edit an existing XLSX, Ruxcel updates supported
parts of the original workbook and preserves table sort metadata. Editing
source values keeps existing Pivot tables. Ruxcel marks them for refresh
when you open the result in Excel. You cannot create a Pivot table with Ruxcel.

[Worksheet.clear](../api.md#ruxcel.Worksheet.clear) removes Pivot tables on the
cleared sheet and their unused caches. It raises `ValueError` if a Pivot
table on another worksheet still uses an Excel table on the sheet you
want to clear.

Charts, drawings, slicers, ActiveX controls and external connections may
stop working after an edit. When you open a workbook for editing, Ruxcel
warns by default if it detects unsupported features. Keep the original and
inspect a saved copy in Excel, even if you saw no warning.

## Styles and tables

`cell.style` describes formatting applied directly to the cell. It excludes
visual effects from table styles and conditional formatting. Use
`patch_style` to change selected fields or `set_style` to replace the whole
direct style. See the [Create guide](create.md).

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
[ExcelTable.apply_spec](../api.md#ruxcel.ExcelTable.apply_spec) for changes to
headers or totals. The table's `column_formats` settings are separate from
an individual cell's direct style.

If a Pivot table uses the Excel table as its source, you can edit body
values and rename the source table. Ruxcel updates the Pivot cache when you
rename it. You cannot delete the source table with `ExcelTable.delete()`,
change its range, headers or column formats, or add or remove columns.
Changes to the table style or totals must keep the same range and columns.
