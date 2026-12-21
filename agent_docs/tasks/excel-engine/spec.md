# Excel Engine

Status: ready-for-agent

## Problem Statement

Users need a single Python library for creating, reading, editing on a
best-effort basis and populating Excel workbooks from templates. The public
API should hide backend selection. The library must work the same way with
files and bytes, support tabular data, styles and controlled Excel templates,
and preserve the supported Workbook model when saving.

## Solution

Build an Excel Engine with a Python API and a Rust core connected through
PyO3. A backend-independent Workbook IR stores the workbook. The reader,
writer and Template Engine transform this model without defining the API.
The first release includes all agreed features for creation, reading, bulk
writes, templates, layout and editing. It preserves PivotTables and
`sortState` when working with existing workbooks.

## User Stories

1. As a Python developer, I want to create a Workbook and an explicit Worksheet so that cell operations are independent of the active sheet.
2. As a Python developer, I want to open an XLSX workbook to inspect and edit an existing spreadsheet.
3. As a Python developer, I want to save a Workbook as XLSX so that recipients can open it in Excel.
4. As a Python developer, I want to open a Workbook from bytes to process uploads without temporary files.
5. As a Python developer, I want to get the saved Workbook as bytes to return it from an HTTP handler or keep it in memory.
6. As a report author, I want to write text, numbers, money, percentages, dates, datetimes, Booleans, formulas, links and Excel errors so that values retain their Excel semantics.
7. As a report author, I want `write` to accept one unambiguous value alias to prevent writing incorrect cell contents.
8. As a report author, I want defaults for money, date, datetime and percent so that values of each kind are formatted consistently.
9. As a report author, I want UTC by default and conversion of aware datetimes to the Workbook time zone so that time exports are deterministic.
10. As a report author, I want immutable Style objects with `UNSET` and partial style updates so that I can reuse formatting without side effects.
11. As a report author, I want to set row heights, column widths, borders, fonts, fills, alignment and number formats to control the report's appearance.
12. As a report author, I want to merge and unmerge cells so that labels and report sections can span multiple cells.
13. As a report author, I want to clear a cell completely to remove its value, style and any intersecting merge.
14. As a report author, I want to clear a Worksheet completely to remove its contents, layout, tables and frozen panes while keeping its name.
15. As an analyst, I want to write rows, columns, matrices and filled ranges in batches to avoid a Python call per cell.
16. As an analyst, I want to write pandas, Polars and Arrow data efficiently while retaining native scalar types.
17. As an analyst, I want to sort a DataFrame by column name and a matrix by header or index before writing so that the output order is predictable.
18. As an analyst, I want to stream large sheets as rows so that read-only processing avoids materializing the entire Workbook.
19. As a report author, I want to create and modify an Excel Table with a range, columns, style, totals row and column formats so that users get a native Excel table.
20. As a report author, I want stable Table sorting with nulls last and formulas moving with their rows so that the result is predictable.
21. As a user editing a Workbook, I want to preserve the original `sortState` to retain the sort metadata of an existing Table.
22. As a user working with PivotTables, I want to preserve them and mark them for refresh so that Excel updates the displayed data after changes.
23. As a template author, I want to use `{{ root.name }}` and dotted paths in cells to substitute values without embedding code in a Workbook.
24. As a template author, I want a single placeholder in a cell to produce a typed Excel value so that dates, numbers and Booleans remain usable in formulas and filters.
25. As a template author, I want string interpolation for placeholders within text to add dynamic data to labels and descriptions.
26. As a template author, I want strict checks for missing context values and invalid repeating rows, with extra keys ignored, so that rendering errors are clear and I can reuse DTOs.
27. As a template author, I want to repeat rows between `{{#items}}` and `{{/items}}` for each collection item to expand lists of invoices and reports correctly.
28. As a template author, I want Formula and Link values so that templates render native formulas and hyperlinks.
29. As a template author, I want formula rendering disabled by default and safe literal substitution when enabled to prevent ordinary context data from injecting formula fragments.
30. As a Workbook user, I want frozen panes to make the generated sheet easy to navigate in Excel.
31. As a user opening a complex XLSX file, I want a warning about unsupported artifacts by default so that I can anticipate possible data loss on a best-effort save.
32. As a user of a known safe XLSX file, I want to disable unsupported artifact warnings through Workbook options to keep controlled workflows quiet.
33. As a library user, I want to read `cell.type`, the string `cell.value` and typed formula, link, error or date/time contents on demand to avoid loading metadata for all cells upfront.
34. As a library user, I want generated workbooks to request recalculation in Excel so that formulas have up-to-date values after opening.

## Agreed API contracts

This section defines the public Python API. The pseudo-signatures describe
the contract independently of the bindings. Examples illustrate the expected
semantics without introducing alternative APIs. If descriptions conflict,
the explicit rules here and in `Implementation Decisions` below take precedence.

### Workbook state model

The library has three distinct modes. Keep them separate.

- `ReadWorkbook` provides read-only access to an existing XLSX file.
  It does not support mutation or saving.
- `Workbook` represents a new workbook or one opened for best-effort editing.
  All changes are immediately visible through the logical state
  `base IR + OperationLog`.
- `Template` is an immutable snapshot of a controlled workbook. Only `render`
  produces a modified result, returning a new, independent `Workbook`.

`commit()` materializes pending operations in the IR without creating a file.
`save()` and `to_bytes()` serialize an immutable snapshot of the logical state
and leave the original Workbook unchanged. Two consecutive saves without
intervening operations are semantically equivalent. Saving to a path writes a
temporary file next to the destination and replaces the destination only after
a successful write. `to_bytes()` uses no temporary file.

### Large XLSX parts and ZIP64

Keep classic ZIP while it can represent every part and the central directory.
This applies to `save()` and `to_bytes()` for new and existing workbooks,
including the result of `Template.render()`. Account for each part's compressed
and uncompressed sizes, offsets, central directory size and entry count, even
when repacking. A threshold on the final XLSX size alone is insufficient.

When the archive demonstrably exceeds these limits, use ZIP64 automatically
only after confirming that desktop Excel opens the final files from both
write paths without repair or data loss. Until then, or if compatibility
checks fail, raise `OSError` identifying the operation and cause. Preserve
the previous contents of the destination file and the logical Workbook state
so the caller can retry. On failure, `to_bytes()` returns no partial result.

There is no public format switch. Range area and estimated XML size alone
do not limit Style operations or `commit()`. The format choice leaves
`LoadLimits` unchanged for subsequent reads and cannot guarantee sufficient
memory for a large workbook. The [small samples](desktop-excel-checklist.md#small-zip64-samples)
have been checked. Until Excel acceptance, writes that exceed classic ZIP
limits fail atomically. [Enabling ZIP64](issues/53-conditional-zip64-output.md)
depends on the Excel acceptance results.

**Large file research goal set on 2026-12-18.** The owner prioritizes support
for XLSX files of 4 GB and above without an artificial Ruxcel size cap. For
valid workbooks with sufficient disk space and `LoadLimits` configured for
a trusted source, the target limit is available RAM. In
[I8](../benchmarks/issues/11-large-xlsx-4gb.md), run a one-time local check
at extreme sizes separately from stable benchmarks. Measure memory use and
time for reading, creation and saving on smaller, reproducible inputs.

### Workbooks and cells

```python
wb = Workbook.new(
    defaults=WorkbookDefaults(timezone="UTC"),
    named_styles={"header": Style(font=Font(bold=True))},
)
ws = wb.add_worksheet("Report")

read_only = Workbook.open_read("source.xlsx")
loaded = Workbook.open_edit("source.xlsx")
loaded_from_bytes = Workbook.open_edit_bytes(data)
template = Workbook.open_template("invoice.xlsx")
result: bytes = loaded.to_bytes()

cell = ws.cell("A1")
raw: str = cell.value
kind: CellType = cell.type
```

A write is visible before `save()`.

```python
ws.write("A1", number=10)
assert ws.cell("A1").value == "10"
assert ws.cell("A1").number == 10

wb.commit()                 # Applies operations to the IR
assert wb.to_bytes()        # Serializes the same observable result
```

`cell.value` is always a string. A blank returns `""`, a formula returns
its expression and a link returns its target URL. `cell.type` is one of
`EMPTY`, `TEXT`, `NUMBER`, `BOOLEAN`, `DATE`, `DATETIME`, `FORMULA`, `LINK`
or `ERROR`. After checking the type, use `number`, `boolean`, `date`,
`datetime`, `formula`, `link` or `error` as appropriate. A mismatched accessor,
including `cell.link` on a non-LINK cell, raises `TypeError`. `date` and
`datetime` return Python `date` and `datetime` objects. `cell.clear()`
removes the value, style and any intersecting merge.

```python
ws.write("A1", number=10)
ws.write("A2", date=date(2026, 9, 6))
ws.write("A3", formula="=SUM(A1:A2)")
ws.write("A4", link="https://example.com")
ws.write("A5", blank=True)
ws.write("A6", error=ExcelError.NA)
wb.commit()
ws.insert_rows(row=5, count=1, format_from="above")
```

`write` accepts exactly one semantic alias, including `blank=True`. Display
text is optional for `Link`. A URL string is shorthand for a link displaying
the URL. `None`, pandas `NA` and `NaT` write a blank and preserve the style.
`clear()` also removes the style.

`Formula(expression, cached_value=None)` accepts cached values of type `str`,
`int`, `float`, `bool` or `ExcelError`. `None` means no cached value. An empty
string specifies a text cache. Numeric cells accept `Decimal`, but the cache
does not. An unsupported type raises `TypeError` and an invalid number raises
`ValueError`.

The 2,080-character limit for a new internal link includes the leading `#`.
Saving a neighboring cell leaves existing addresses unchanged.

An empty external address, an address containing only spaces or an invalid
XML character raises `ValueError` on write. If the new workbook writer
produces an empty `Target` when parsing a file address, `save` and `to_bytes`
raise `OSError`. In a source workbook, a hyperlink's `r:id` must match exactly
one `hyperlink` relationship with a nonempty target. Multiple cells can use
the same relationship. Internal links without `r:id` retain their `location`.

External addresses with existing `%HH` sequences retain them without
re-encoding the percent sign. `%2F` and `%252F` remain distinct addresses.
Pass a correctly encoded URL. The writer and patcher may handle a mixture of
spaces and pre-encoded sequences differently.

`freeze_panes(0, 0)` unfreezes panes. At least one row and one column must
remain scrollable.

`write` without `style` preserves the cell's current direct style. With
`style=...`, the supplied Style fully replaces the direct style. Number
formats take precedence in this order on write — `style.number_format`,
the semantic alias format, then the cell's existing format. Thus `money=10`
intentionally replaces a previous date format with the default money format,
while `number=10` preserves the existing format if neither an explicit Style
nor a semantic format is supplied.

Date and datetime writes through a matrix, row, column, Range fill or
DataFrame use the workbook's date and datetime formats. An explicit column
format takes precedence when writing a Table. Whole-cell template substitution
preserves the number format set in the template. Compilation accounts for
explicit General and format code resets through Style. The Table format
applies to styled body cells. After clearing a cell or removing the column
format, a date without a direct format uses the Workbook defaults.
With `Template.compile`, changing only the font after clearing a cell does
not restore the column format. If the template is saved first, the XLSX file
retains no history of clearing. The explicit column format then applies to
a styled cell with format code zero in a General column.
Removing a column format preserves explicit edits to a cell's style.
After saving, identical cell and column format codes may be indistinguishable.

Preserve a nonzero ID for an unrecognized format in the source XLSX. A zero
ID alone cannot distinguish explicit General from implicit General. In that
case, date substitution uses the workbook format. Reading DATE and DATETIME
from XLSX depends on recognizing the format code.

| Input | Result | Style |
|---|---|---|
| `text=""` | Empty text string | Preserved |
| `blank=True`, `None`, `NA`, `NaT` | Blank | Preserved |
| `cell.clear()` | Blank | Removed along with any intersecting merge |
| `formula=...`, `Link`, `ExcelError` | Native Excel object | Preserved unless explicitly replaced |

`cell.style` returns a detached, immutable, complete direct Style with Excel
defaults and no `UNSET` fields. It never returns `None` or an internal StyleId.
It does not compute the visual effects of Table styles or conditional
formatting. Existing XLSX conditional formatting rules survive unchanged.
Version 1 has no API to read, create or modify them.

A `Style` with `UNSET` is a sparse description. `patch_style(style)` changes
only specified fields, and `None` explicitly resets a field to its Excel
default. This rule applies recursively. `Style(font=UNSET)` leaves the font
unchanged, `Style(font=None)` resets the entire font and
`Style(font=Font(bold=True))` changes only `bold`. `Font(color=None)` resets
only the color.
`cell.set_style(style)` and `range.set_style(style)` replace the entire style,
so `UNSET` means the Excel default. `Style.default()` explicitly resets every
field to its Excel default. An empty `Style()` is a no-op only for `patch_style`.
There is no separate full no-op style or `clear_style()`. `write(..., style=style)`
applies the Style as a complete replacement on the target cell. Cell exposes
`style`, `set_style`, `patch_style` and `set_named_style`. Range exposes only
the three mutating methods. There is no `range.style` because cells in a
range may have different styles.

In v1, `Style` contains `font`, `fill`, `border`, `alignment` and
`number_format`. `Font` supports name, size, bold, italic, underline,
strike and `Color`. `Fill` supports solid and `Color`. `Border` has left,
right, top, bottom and diagonal sides, each with a style and `Color`.
`Alignment` supports horizontal and vertical alignment, wrap, shrink,
indent and rotation.

`Color.hex("#RRGGBB")`, `Color.rgb(r, g, b)` and `Color.rgba(r, g, b, a)`
create an immutable value object with a normalized `#RRGGBB` value. RGB
channels are integers in `0..255`. Alpha must be `255` or `1.0`. Other
values raise `ValueError` because Excel cell styles cannot preserve the
visual effect of transparency. Theme, indexed and tinted colors, along with
`quotePrefix`, `pivotButton` and other noneditable style fields, survive
from the source XLSX until the corresponding field is replaced. They are
outside the v1 public API.
Reading theme, indexed or tinted colors normalizes them to RGB. A
`patch_style` call that leaves color unchanged preserves its original form.
`set_style(cell.style)` or applying that Style to another cell materializes
the color as RGB. Version 1 excludes `protection`. Style colors accept only
`Color`. `number_format` accepts any nonempty Excel format string without
parsing it. All Style constructors are keyword-only. Fields default to
`UNSET`, and `None` resets a field during a patch. `Font.name` must be a
nonempty string and `Font.size` a finite positive number. `underline` accepts
`single`, `double`, `singleAccounting` or `doubleAccounting`.
`Fill.pattern` accepts only `solid`. `BorderSide.style` must be a valid
OOXML border style. `Alignment.horizontal` and `vertical` must be valid
OOXML alignment values, `indent` a nonnegative integer and `rotation` in
`-90..90` or `255`. Invalid enumerated Style values raise `ValueError`
before the Workbook changes.

Style operations follow Python call order. `set_style` and `set_named_style`
fully replace the direct style of intersecting cells. `patch_style` changes
only specified fields. `write()` preserves the current style when `style`
is omitted and replaces it when supplied. `clear()` removes both the value
and the direct style.

To derive a reusable style, `Style.apply(patch)` returns a new Style and
leaves the original unchanged. It follows the same recursive rules as
`patch_style`.

```python
base = ws.cell("A1").style
emphasis = base.apply(Style(font=Font(bold=True)))
ws.range("A2:A100").set_style(emphasis)
```

```python
wb = Workbook.open_edit(
    "report.xlsx",
    named_styles={
        "header": Style(font=Font(bold=True), fill=Fill(color=Color.hex("#1F4E78"))),
        "currency": Style(number_format="#,##0.00 ₽"),
    },
)
ws = wb.worksheet("Report")
ws.range("A1:F1").set_named_style("header")
```

Pass `named_styles` to `Workbook.new`, `Workbook.open_edit` or
`Workbook.open_edit_bytes` to define an immutable, library-only registry
for the editable Workbook. `set_named_style` immediately resolves the name
to a Style and applies it as a full replacement. The name is never serialized
to XLSX, and the cell keeps no reference to the registry. Opening a workbook
does not import Excel named styles into the registry. `ReadWorkbook` and
`Template` have no registry. An unknown name or missing registry raises
`KeyError` before the Workbook changes.

`Workbook.open_read` and `Workbook.open_read_bytes` return a `ReadWorkbook`
that supports neither mutation nor saving. `Workbook.open_edit` and
`Workbook.open_edit_bytes` return an editable Workbook.
`Workbook.open_template` and `Workbook.open_template_bytes` return a Template
that supports only rendering. `Template.compile(workbook)` remains available
to compile a controlled workbook into a Template.

### Range and bulk writes

```python
items = ws.range("A1:C10")
items.clear()
items.merge()
items.set_style(header_style)
items.patch_style(Style(font=Font(bold=True)))
items.set_named_style("header")

ws.write_row("A1", ["Product", "Qty"])
ws.write_column("A2", ["Laptop", "Mouse"])
ws.write_matrix("B2", [[2, 900], [5, 20]])
ws.fill_range("D2:D100", value=0)
```

Range applies an operation to the entire rectangle. `write_matrix`,
`write_dataframe` and `fill_range` snapshot their inputs at call time and
create one batch operation without per-cell Python API calls. With
`fill_range` and `Range.fill`, every cell receives the same Formula expression
and optional cached value. References stay fixed. An empty string differs
from a missing cache.

Expressions and template substitutions retain outer braces, even without
a leading `=`. New workbooks retain the existing handling of `{=…}` on write.
The public API does not create array formula groups.

Creating or modifying a Formula has a limit of 8,192 Unicode characters,
excluding the leading `=` marker. For a new workbook, the count includes
function prefixes the writer adds to XLSX. Template substitution, reference
shifts or Table total generation may lengthen an expression. Check the final
length before changing the workbook. Leave long expressions in the original
workbook untouched during unrelated edits.

Operations follow Python call order. A lazy batch operation always owns an
input snapshot. Subsequent changes to a list, DataFrame or buffer by the
caller cannot affect the result. Operations that change the coordinates of
existing data (`insert_rows` and sorting) require a prior `commit()`.

`Range.clear()` intersecting a Table can clear only its body and leaves
the boundaries unchanged. Intersecting the header row, totals row or Table
boundary raises `ValueError`. Use `ExcelTable.delete()` to remove the Table
along with its data and formatting. `merge()` is valid only for a range
outside any Table that does not overlap another merge. It preserves the
anchor and removes the values and styles of the other cells. `unmerge()`
does not restore removed data. Writing to a non-anchor cell in a merge
raises `ValueError`.

Formula group protections apply to merges, sorting and Table deletion even
without a prior read of `Cell.formula`. If part of a shared group is removed,
the remaining formulas receive independent expressions adjusted for relative
references. Deleting a spill anchor clears its results while preserving
direct styles outside the operation's range.

### Excel Table

```python
spec = TableSpec(
    headers=["Item", "Amount"],
    name="Sales",
    sort_by=[SortKey("Amount", descending=True)],
)
table = ws.write_matrix("A2", rows, table=spec)

current = table.spec              # Detached, mutable snapshot
current.totals = {"Amount": "sum"}
wb.commit()                       # current retains sort_by
table.apply_spec(current)         # Validate and apply atomically

same = ws.table("Sales")
top_left = same.top_left
same.delete()
```

Create a Table with `write_dataframe(..., table=...)`,
`write_matrix(..., table=...)` or `add_table(range, spec)`. `headers` and
`header_first_row=True` are mutually exclusive. `totals=None` removes the
totals row. An empty mapping raises `ValueError`. Modify a Table only through
`apply_spec`. There is no separate `convert_to_range`.

Creating an Excel Table or shrinking its range requires at least one body row.
Count the rows in the final range and subtract the actual header and totals
rows. A row containing only blanks counts as data. For a source Table with
`headerRowCount="0"`, the first row counts as data.

In both new and existing workbooks, `write_matrix` and `write_dataframe` with
a Table, `add_table` and shrinking through `apply_spec` raise `ValueError`
before modifying the workbook if the result would have zero body rows.
Cells, styles, tables, adjacent data and pending operations remain intact.
The library never inserts a data row automatically. This prevents a late
failure on save and a self-reference in a totals formula over an empty range.

| Operation | Result when all other conditions are met |
| --- | --- |
| `add_table("A1:A1", TableSpec(header_first_row=True))` over a header | `ValueError`, even when totals are requested |
| `add_table("A1:A1", TableSpec(headers=["Value"]))` over data | Header in A1, original data row in A2 |
| `write_matrix("A1", [["Value"], [None]], table=TableSpec(header_first_row=True))` | Table A1:A2 with one body row |
| Shrink a Table with a header in A1 and data in A2 to A1:A1 | `ValueError`, original range and A2 value preserved |

**Source Table without a body.** Such a Table can be opened and saved,
including after edits to other cells. If the body remains empty after
`apply_spec`, the only permitted operations are reapplying an unchanged
`TableSpec`, renaming the Table and changing its built-in style. These
operations preserve the structure and existing totals without automatically
generating formulas over an empty range.

Changing the range, headers, `column_formats` or totals, or requesting a
sort, raises `ValueError` before any workbook change if the result has zero
body rows. Combining permitted and prohibited edits rejects the entire call.
For example, a Table with only a header in A1:B1 can be renamed. Adding
totals below the header fails because the totals row does not form a body.

Expanding A1:B1 to A1:B2 without totals creates a body row, so the usual
`apply_spec` rules apply. Deleting through `delete()` remains a separate
operation. [Pivot source restrictions](../../adr/0003-pivot-dependency-rules.md)
apply regardless of row count.

`column_formats` maps header names to nonempty Excel format strings.
`totals` accepts only `sum`, `average`, `count`, `min` and `max`. Version 1
does not support labels or custom formulas. `style` must be a built-in Excel
style name in the ranges `TableStyleLight1`…`TableStyleLight21`,
`TableStyleMedium1`…`TableStyleMedium28` or `TableStyleDark1`…`TableStyleDark11`.

`TableSpec.sort_by` is the only sort option. A stable sort reorders the body
rows before Table creation, excluding the header and totals rows. `SortKey`
accepts a header name or a 1-based Table column index. `write_matrix` and
`write_dataframe` have no separate sort option.
All nonblank keys must have the same type, one of TEXT, NUMBER, DATE, DATETIME
or BOOLEAN. Blanks always come last in either direction. Formula, Error, Link
and mixed key types raise `ValueError`. Sorting moves the entire cell,
including its formula, style and Link relationship.

When editing an XLSX file, a date in a source cell with `t="d"` may have no
Workbook representation. Moving a header or adding totals must preserve a
nonempty date. Sorting a body containing such a date raises `ValueError`
before rows change, even if the sort key is in another column. After an
explicit clear or replacement, the cell's current contents apply. A styled
blank alone does not block the operation. Renaming a table or header preserves
a date under the previous totals function.

If a hyperlink spans multiple cells, the ban on sorting by Link applies to
each of them. Portions outside the table stay in place.

`ExcelTable.spec` returns a detached, mutable snapshot. Editing the snapshot
alone leaves the workbook unchanged. Only `apply_spec()` validates and applies
it atomically. Changing the range leaves cells in place. Overlap with another
Table, a merge or an occupied totals row is prohibited.

New and renamed Tables accept names up to 255 characters long, containing
ASCII letters, digits and underscores. The first character must be a letter
or underscore. Names are unique across the workbook regardless of case and
must not match an A1 address within the worksheet grid. This rule leaves
names in source files unchanged. `RC`, `R2C` and `R2C1` remain valid.
If no name is supplied, creation selects an unused name of the form `TableN`
and `apply_spec` retains the current name.

A direct value write to a header or totals row rejects the entire operation
with `ValueError`. Body values and the formatting of any row can change.
When moving a header, the destination may be empty, contain matching text
or hold a total that the same table is about to vacate. Use `apply_spec`
to change the table's own headers. In a source table without a header row
(`headerRowCount="0"`), the first row contains data.

Call `commit()` to complete pending writes before `add_table` inserts explicit
headers or sorts existing rows. The same rule applies to `apply_spec` with
a nonempty `sort_by` even if the sort keys are unchanged. This includes
pending writes on other sheets. Creating a table over an existing range
without shifting or sorting does not require `commit()`.

`column_formats` belongs to the column specification and applies to the
body. Changing a single cell's direct style or clearing the cell leaves
this option unchanged. Older files without column format metadata retain
direct cell styles. Replacing and then removing a column format may restore
the original direct format of an existing workbook. A new cell without
its own formatting retains `General`.

If a Table is a PivotTable source, writes to body values are allowed.
`apply_spec()` permits style changes and, when there is a body, changes
to totals that leave the columns and range intact. Renaming is allowed
and updates dependent PivotTable caches. Changing the range, headers or
column formats, adding or removing columns or deleting the Table raises
`ValueError` before any change.

### Editing source sheets and relationships

An internal `pivotTable` relationship identifies the PivotTable output sheet
even when `pivotTableParts` is missing. When clearing an output sheet, keep
the shared cache and its records until the last consumer is cleared.
Relationships with unsuitable targets must leave no references to deleted
parts in the saved workbook.

Inserting or repeating rows must not move an ordinary range used as a
PivotTable source. An allowed shift of the output area updates its coordinates
both in the workbook and in the `location` of the source PivotTable part.

When cells change in an existing workbook, an existing `dimension` element
reflects the bounds of written cells, including blanks with direct styles.
This applies to insertion, template repetition and Table totals. Leave
`dimension` absent if it was missing. On an empty sheet, an existing range
becomes `A1`. Use the sheet's own namespace for cells and rows.

A blank cell such as `<c s="2"/>` without an address occupies the first column
at the start of a row or the next column after the preceding cell. Preserve
its coordinate when editing adjacent data. A normal open rejects files
with cells outside the sheet bounds. Cells containing values or formulas
still require explicit addresses.

In relationship attributes, numeric XML character references in a namespace
URI are equivalent to the characters themselves.

### Template

```python
template = Template.compile(workbook)
rendered = template.render({
    "customer": {"name": "Ada"},
    "items": [{"name": "Service", "amount": 100}],
    "total": 100,
})
```

Substitutions use `{{ root.customer.name }}`. Place `{{#items}}` and
`{{/items}}` on separate rows to mark repeating rows. Use `{{ item.name }}`
inside the block and access shared context only through `root`. A Template
does not compute aggregates. Formulas in or around repeating rows are
prohibited. Rendering formula placeholders is disabled by default.

Each marker occupies a separate nonempty row and disappears on render.
Nested, overlapping or unmatched blocks raise `ValueError`. An empty
collection removes the entire block. Only rows or contiguous groups of
rows can repeat. Arbitrary rectangular regions cannot repeat. A missing
path is an error, while explicit `None` counts as a present value. Extra
context keys are ignored.

The `Template.render` context and nested paths accept `Mapping`, including
`UserDict` and `MappingProxyType`. A single `Formula` substitution takes
the expression and cache from the same object. Missing-field errors
identify the original cell address or the row range of the repeating
block. The `TableSpec` constructor and properties and the `named_styles`
parameter also accept `Mapping` and copy its contents. Passing a list of
pairs in place of a `Mapping` raises `TypeError`.

A cell consisting of exactly one placeholder receives a typed Excel value.
In text interpolation, `None` becomes an empty string, `bool` becomes `TRUE`
or `FALSE` and `date` and `datetime` become ISO-8601 strings. Escape literal
`{{` and `}}` as `{{{{` and `}}}}`. A malformed placeholder raises `ValueError`.

A repeating block cannot intersect a merge or an Excel Table. Links are
allowed. Repetition copies both the display value and the relationship.
Formulas inside or below a block, or referencing its rows, are prohibited.
When formula rendering is enabled, placeholders are allowed only outside
Excel string literals. Scalars become safe Excel literals. Only `Formula`
can supply raw formula syntax.

Substitution in a Table header or total is prohibited just like a direct
write to a protected row. Body substitution is allowed. Moving a table
also moves its existing filter and sort condition ranges. Changing only
the Table boundary with `apply_spec` leaves cells in place and does not
by itself shift sort addresses.
Formula overlap checks use the entire group range, including blank positions.

### Text without a formula

Read a nonempty `<v>` in a source cell with `t="str"` and no `<f>` as
`CellType.TEXT`. Preserve leading zeros, spaces and exact text after
decoding XML and Excel escape sequences. A date style, numeric appearance,
Boolean spelling or leading `=` leaves the type unchanged. This preserves
product codes such as `0012` in both the Workbook and the stream.

For the same cell type, distinguish explicitly empty text from a missing
value. This preserves the difference between `text=""` and Blank regardless
of the XML representation.

| Contents of a `t="str"` cell without `<f>` | `cell.type` | `cell.value` |
| --- | --- | --- |
| `<v/>` or `<v></v>` | `CellType.TEXT` | `""` |
| No `<v>` in `<c …/>` or `<c …></c>` | `CellType.EMPTY` | `""` |
| `<v> </v>` | `CellType.TEXT` | `" "` |

In the selected columns, `scan_batches` counts empty text when determining
the last row to emit. A blank alone does not extend the output. Preserve
intervening blank rows up to the next value.

Both rules apply to paths and bytes, reading, editing, rendering a source
template and both `scan_batches` metadata modes. For unchanged cells,
preserve the type and contents through `save()`, `to_bytes()` and reopening.
The rules for Formula, Template substitution and hyperlink representation
remain in force.

### Boolean values

For `t="b"` without `<f>`, the following pairs of `<v>` values are equivalent.
This prevents explicit `false` from turning into True on read and save.

| Contents of `<v>` | `cell.type` | `cell.boolean` | `cell.value` |
| --- | --- | --- | --- |
| `0`, `false` | `CellType.BOOLEAN` | `False` | `"FALSE"` |
| `1`, `true` | `CellType.BOOLEAN` | `True` | `"TRUE"` |

After joining XML text and CDATA, trim spaces, tabs, CR and LF from both
ends. Recognize the four forms without regard to ASCII case. Preserve
internal whitespace. Without a formula, a missing `<v>`, `<v/>`, `<v></v>`
or XML whitespace alone means Blank (`CellType.EMPTY`). Preserve the style.
Such a cell alone does not extend the stream. This prevents source XML
formatting from producing a spurious True value.

With `<f>`, preserve `CellType.FORMULA` and the expression. Apply the same
case and whitespace rules to the `t="b"` cache. Preserve both APIs' types
and the distinction between an empty result and a missing cache.

| Processed value | `has_cached_value` | `Formula.cached_value` | `BatchCell.cached_value` |
| --- | --- | --- | --- |
| `0`, `false` | `True` | `False` | `"0"` |
| `1`, `true` | `True` | `True` | `"1"` |
| Empty `<v>` | `True` | `""` | `""` |
| No `<v>` | `False` | `None` | `TypeError` on access |

Reject any other nonempty value, including cached values, and identify
the operation, sheet and cell address. This prevents `2`, `00` or `yes`
from silently turning into True. Raise `OSError` when opening a Workbook
for reading, editing or use as a template. In `scan_batches`, validate
values in the selected rows and columns. Raise `ValueError` on `next()`
for the affected batch without returning partial results. The iterator
is exhausted, and earlier batches remain available.
[LoadLimits checks](#streaming-limit-checks) also apply to skipped XML.

The same rules apply to paths and bytes, read, edit, render and both
`scan_batches` metadata modes. Preserve Boolean semantics on reopening.
Continue writing `0` and `1` for new and explicitly overwritten Boolean
values. The text `false` in a text cell stays text.

### LoadLimits constructor

All four parameters are optional. Positional, keyword and mixed calls are
supported. Parameter order and defaults match across the runtime,
`inspect.signature`, stub and API Reference.

| Position | Parameter | Default |
| ---: | --- | ---: |
| 1 | `max_compressed_bytes` | 104 857 600 |
| 2 | `max_uncompressed_bytes` | 1 073 741 824 |
| 3 | `max_compression_ratio` | 100 |
| 4 | `max_xml_depth` | 128 |

Omitted parameters retain their defaults. Passing a parameter both by
position and by name raises `TypeError`. The fixed order preserves existing
calls. Use keyword arguments for limits in all documentation examples
because type checkers cannot distinguish the two byte counts.
The `load_limits` argument of `scan_batches` remains keyword-only.

### Streaming row batches

```python
def scan_batches(
    source: bytes | str | PathLike[str],
    *,
    sheet: str,
    config: BatchConfig,
    load_limits: LoadLimits | None = None,
) -> BatchScanner: ...
```

For both paths and bytes, `source` can still be positional or named.
`sheet` and `config` are required. All parameters after `*` are keyword-only.
Omitting `load_limits`, passing `None` or passing `LoadLimits()` applies the
same limits. XLSX files may be up to 100 MiB, total uncompressed parts up
to 1 GiB, each part's compression ratio up to 100:1 and XML depth up to
128 inclusive. Passing any other type for `load_limits` raises `TypeError`.
Checks cannot be disabled.

For a trusted source, adjust individual limits and leave the others at
their defaults. The previous call form remains valid, but workbooks above
a default limit require explicit configuration. Passing `LoadLimits` directly
allows reuse of Workbook limits without the warning settings from `OpenOptions`.
`BatchConfig` continues to control row output.

```python
import ruxcel as xl

config = xl.BatchConfig(
    start_row=2,
    start_column="A",
    end_column="F",
    batch_size=1_000,
    metadata=False,
)

with xl.scan_batches("report.xlsx", sheet="Data", config=config) as batches:
    for batch in batches:
        assert isinstance(batch, xl.RowBatch)
        for row in batch.rows:
            for cell in row:
                process(cell.value, cell.type)

# For a trusted workbook with a high compression ratio
limits = xl.LoadLimits(max_compression_ratio=200)
with xl.scan_batches(
    "trusted.xlsx", sheet="Data", config=config, load_limits=limits,
) as batches:
    for batch in batches:
        process_rows(batch.rows)
```

`start_row` is 1-based, `end_column` is required and `batch_size` must be
positive. Each `RowBatch(start_row, rows)` is rectangular and contains
immutable `BatchCell` objects. They support the Cell read interface without
mutation. Preserve blank gaps and omit trailing blank rows. `end_column`
limits output and materialization. The reader still scans XML to the right
of that column sequentially. Without `metadata=True`, hyperlinks appear as
TEXT. With it, they appear as LINK and `BatchCell.value` returns the URL.
A Formula in a BatchCell contains only an expression and optional cached
value, without formula group metadata.

The streaming reader is a context manager. The library closes sources
opened by path. Callers retain ownership of bytes. If corruption in an XLSX
file is detected after several batches, the error surfaces on the next
iteration. Previously returned batches remain valid. The stream builds
no Workbook IR and materializes only cells in the selected rectangle,
skipping XML to the right of `end_column` sequentially. After `close()`
or leaving the context, the iterator is exhausted. Repeated `close()`
calls are allowed. Rows already returned remain available.

When opening a Workbook for reading, editing or template use, paths and
bytes have identical limits. Check total uncompressed size, per-part
compression ratio and XML depth before building the Workbook. Values
exactly at a limit are valid. Depth includes the root and empty elements.
When warnings are enabled, opening a Workbook with unsupported objects
in read, edit or template mode issues one warning naming the method called.
An internal workbook relationship to a `connections` part identifies
external connections. Ruxcel does not contact the data source.

#### Streaming limit checks

Check limits in stages so callers can receive rows without decompressing
other sheets and can stop reading early. Follow the same sequence for paths
and bytes with both default and explicit limits.

1. Before returning the first batch, check the XLSX size, the sum of the
   declared uncompressed sizes of all ZIP parts and the declared compression
   ratio of each part. For paths, limit input size before loading the entire
   file.
2. During decompression, track the actual size and compression ratio of parts
   being read. Count each part once in the package total even on repeated
   passes. Check the depth of all XML being read, including the root and
   empty elements, skipped subtrees and columns to the right of `end_column`.
   This also applies to preliminary reads of shared strings, styles and
   hyperlinks. Values exactly at any limit are valid.
3. Exceeding a limit raises `OSError` naming `scan_batches` and the limit.
   An error before the first batch appears on the first `next()`. A later
   error appears on `next()` for the affected batch. No part of that batch
   is returned. The iterator is exhausted and earlier `RowBatch` objects
   remain available.

A successful stream read cannot establish the depth of unread XML.
For example, suppose `start_row=1`, `batch_size=1000` and the XML depth
exceeds the limit at row 2001 of sheet `Data`. All other limits hold.

| Read | Observable result |
| --- | --- |
| `Data`, `metadata=False`, sequential row reading | Two batches covering rows 1–2000 are available. The third `next()` raises `OSError` |
| `Data`, `metadata=True`, hyperlink search across the sheet | The preliminary pass detects the violation. The first `next()` raises `OSError` |
| Another sheet, without reading the XML of `Data` | The XML depth of `Data` goes unchecked. Its declared sizes and compression ratio are still checked |

### DataFrame adapters

`pandas`, `polars` and `pyarrow` are optional. Install the corresponding
extras `ruxcel[pandas]`, `ruxcel[polars]` and `ruxcel[arrow]`. Calling an
adapter API without the required extra raises `ImportError` with installation
instructions. pandas and Polars use Arrow. The DataFrame index and Polars
row index are omitted.

`write_dataframe` validates values as supplied by pandas. A numeric `NaN`
raises `ValueError`. For example, pandas may convert `[1, None]` to a
`float64` column containing `NaN` before the call. If the column retains
`None`, `pd.NA` or `pd.NaT`, those values are written as Blank. For numbers
with missing values, use `pd.Series([1, pd.NA], dtype="Float64")`.

Arrow decimal support covers `Decimal128` and `Decimal256` with the common
limit of 15 significant digits. In `Decimal32` and `Decimal64` columns, any
non-`null` value, including 0, raises `ValueError`. Without an Excel Table,
a column with no rows produces only a header. An all-`null` column produces
a header and blank cells.

MultiIndex, nested Arrow types, object/string/datetime64 buffers and
non-contiguous or big-endian NumPy/memoryview buffers raise `ValueError`.
Only two-dimensional C-contiguous, native-endian buffers with a primitive
bool, signed or unsigned integer, float32 or float64 dtype are supported.
An empty DataFrame with columns writes headers without a Table. Requesting
an [Excel Table](#excel-table) in this case raises `ValueError` before
headers are written, even with totals. A DataFrame without columns raises
`ValueError`. Duplicate headers are allowed only outside a Table.

`memoryview` supports explicit native byte order and integer formats `n`
and `N`. For nonempty buffers, check the shape and starting cell against
sheet bounds before unpacking. Skip writes with zero height. For zero
width, still account for height. Table creation requires nonempty data.

A DataFrame timestamp represents an instant. If no time zone is specified,
treat the source time as UTC. As with individual writes, XLSX stores the
local time in the Workbook time zone without an offset. If the year falls
outside 1–9999 before conversion, in UTC or after conversion to the workbook
time zone, raise `ValueError` before changing the sheet. This rule leaves
calendar dates without a time component unchanged.

## Current decision status

[Issue map](map.md) · [Acceptance criteria](#testing-decisions) · [Excel checks](desktop-excel-checklist.md)

The streaming contract and LoadLimits calling conventions appear above.
Check the stub with mypy and Pyright. Prepare
[one sdist and nine wheels](issues/41-prepare-pypi-release.md) from a clean
revision for CPython 3.12–3.14. Run internal measurements after automated
acceptance and row insertion checks. Repeat affected measurements after fixes.

## Implementation Decisions

- The public API exposes explicit Workbook and Worksheet objects. Workbook has no active sheet.
- Python calls go through PyO3 to the Rust core. The backend-independent Workbook IR holds worksheets, cells, scalar values, formulas, styles, dimensions, merges, tables and deferred WriteBlock data.
- calamine reads values, basic structure and formulas on sheets without shared formulas. The OOXML reader supplies supported styles, layout, tables, sortState and PivotTable metadata. rust_xlsxwriter writes new XLSX workbooks. The OOXML Patcher saves changes to existing workbooks.
- Editing an existing Workbook is best-effort. By default, opening a workbook warns about unsupported charts, slicers, ActiveX controls, external connections and drawings. `OpenOptions(warn_on_unsupported_artifacts=False)` disables the warning.
- `Workbook.open_read_bytes`, `Workbook.open_edit_bytes`, `Workbook.open_template_bytes` and `Workbook.to_bytes()` have the same semantics as their path-based counterparts.
- `WorkbookDefaults` holds semantic defaults. UTC is the default time zone. Naive datetimes are treated as UTC. Aware datetimes are converted to the Workbook time zone before writing an Excel value without time zone information.
- `write` accepts exactly one alias. Missing or conflicting aliases raise TypeError. An explicit number format takes precedence over the alias format.
- Styles are immutable value objects interned by content. `cell.style` returns the direct style without computing Table or conditional formatting. `Style` includes font, fill, border, alignment and number format. Protection is excluded. Its colors are public `Color` objects created with `Color.hex`, `Color.rgb` or `Color.rgba` with opaque alpha. `number_format` accepts any nonempty Excel format string without parsing. Invalid enumerated values raise ValueError before any change.
  Theme, indexed and tinted colors are normalized to RGB on read. Only a patch that leaves the color unchanged preserves the original representation. Calling `set_style` or reapplying a Style converts the color to RGB. Other noneditable fields, including row and column styles and conditional formatting, survive an XLSX round trip until the corresponding object changes. They have no public API.
  `Style` and its nested value objects distinguish leaving a field unchanged, resetting it and replacing it. In `patch_style`, `UNSET` leaves a field unchanged, `None` resets it to the Excel default and a supplied value object recursively changes only specified fields. For full replacement with `set_style` or `write(..., style=...)`, `UNSET` means the Excel default. Number format precedence starts with `style.number_format`, followed by the semantic alias format and then the existing cell format.
  Named styles form an immutable, library-only registry supplied to an editable Workbook at `new` or `open_edit`. Applying a name resolves it to a Style for full replacement without creating an Excel Cell Style. ReadWorkbook and Template have no registry.
- Workbook stores `base IR + OperationLog`. Each successful operation passes validation and is immediately visible through the logical overlay of the log, even if materialization and optimization occur later. `Workbook.commit()` atomically materializes all pending operations in the base IR and clears the log without creating an XLSX file. Batch operations snapshot inputs at call time.
  `Range.set_style` and `Range.patch_style` are stored as a sequence of lazy rectangular style blocks in call order. Individual cells remain unmaterialized until a specific cell is read, `commit()` runs or serialization begins. Materialization combines blocks into final regions. XLSX stores per-cell styles because it lacks support for arbitrary Range styles.
  Optimization is internal, with no public `optimize()`. It preserves observable order, interns identical styles, safely combines consecutive changes to the same property and retains final dimensions. In particular, compatible `write()` and subsequent `set_named_style()` calls on the same cells combine into one final change during materialization or serialization. Reads between the calls still see the intermediate state. Optimization excludes `merge → unmerge`, template regions and metadata.
  `save()` serializes an immutable snapshot of the logical state and leaves the Workbook unchanged. Another save without changes is semantically equivalent to the first. Saving to a path writes a temporary file next to the destination and replaces it only on success. `to_bytes()` uses no temporary files.
- `Worksheet.cell(address).clear()` removes the cell's style and contents and undoes any intersecting merge. `Worksheet.clear()` also removes merges, tables, frozen panes and row and column dimensions, preserving the Worksheet name. If the sheet contains PivotTables, `Worksheet.clear()` removes them and any caches no longer in use. Clearing a Table that serves as a PivotTable source on another sheet raises ValueError.
- `merge` follows Excel behavior. It requires a nonoverlapping range outside a Table, preserves the anchor and removes the values and styles of the other cells. `unmerge` keeps the anchor without restoring removed data. Writing to a non-anchor cell in a merge raises ValueError. For convenience, `clear` first undoes any merge intersecting the cell being cleared.
- `Worksheet.insert_rows(row, count=1, format_from="above")` inserts `count` whole rows before `row` and requires a prior `Workbook.commit()`. It updates A1 references and ranges in all formulas, including absolute and mixed references and quoted sheet names. Structured references stay unchanged. External workbook references, 3D references and other unrecognized formula constructs raise ValueError before any change. New rows inherit the style and height of the row above. `format_from="below"` selects the row below. New rows contain blank values. Insertion intersecting an Excel Table or PivotTable output area raises ValueError. There is no separate `ExcelTable.insert_rows`.
- A fixture created in desktop Excel defines the behavior of `insert_rows` for merged ranges, hyperlinks and frozen panes. This fixture is the normative contract and is checked in the regression suite.
- `write_row`, `write_column`, `write_matrix`, `write_dataframe` and `fill_range` create batch operations. A matrix must be rectangular and fit within Worksheet limits. Operations changing the coordinates of existing data require a prior `Workbook.commit()`. This applies to `insert_rows` and sorting. A commit materializes an entire intersecting WriteBlock. The API makes no guarantee of partial materialization.
- `TableSpec.sort_by` is the only sort option. `SortKey` accepts a header
  name or a 1-based Table column index. `write_matrix` and `write_dataframe`
  accept no separate sort option.
- pandas, Polars and pyarrow are optional extras available as `ruxcel[pandas]`, `ruxcel[polars]` and `ruxcel[arrow]`. Calling the corresponding API without the required extra raises ImportError with specific installation instructions. pandas and Polars use Arrow for conversion. Arrow data crosses the Python/Rust boundary through the Arrow C Data Interface. Unsupported nested Arrow types raise a clear error without implicit string serialization.
- `write_matrix` also accepts a NumPy array or `memoryview` without another extra if it is a two-dimensional C-contiguous, native-endian buffer with a primitive dtype of bool, signed or unsigned integer, float32 or float64. Object, string, datetime64, non-contiguous and big-endian buffers raise ValueError. The input is still captured in a snapshot at call time.
- The pandas index and Polars row index are omitted. MultiIndex raises ValueError. Categorical and dictionary values expand to the corresponding scalar, timestamps are normalized as datetimes and nested Arrow types raise ValueError. Decimal follows the shared limit of 15 significant digits. Duplicate headers are allowed without a Table and raise ValueError with one. An empty DataFrame with columns writes headers only without a Table. Requesting a Table or supplying no columns triggers the [rejection rule](#dataframe-adapters).
- Wherever a scalar is accepted, `None`, pandas `NA` and `NaT` write a blank and preserve the style. `clear()` also removes the style. An empty string remains text. `blank=True` explicitly writes a blank through `write`. Booleans are distinct from numbers. NaN, infinity and numbers (`int`, `float`, `Decimal`) with more than 15 significant digits raise ValueError. Excel serial date 60 is read as a raw number with its number format for an exact round trip.
- Cell reads are lazy. `cell.value` always returns the original string content without loading metadata. A blank returns `""`, a formula its expression and a link its destination URL. `cell.type` returns `EMPTY`, `TEXT`, `NUMBER`, `BOOLEAN`, `DATE`, `DATETIME`, `FORMULA`, `LINK` or `ERROR`. To identify dates and datetimes, it reads only that cell's number format on demand. After checking the type, callers can use typed properties `number`, `boolean`, `date`, `datetime`, `formula`, `link` and `error`. A mismatched property raises TypeError. In particular, `cell.link` raises TypeError when `cell.type is not CellType.LINK`. `date` and `datetime` return `datetime.date` and `datetime.datetime`, respectively.
- `cell.formula` loads formula group metadata lazily and returns the expression, `cached_value` and `has_cached_value`. The cache may be stale. The public API treats ordinary and shared formulas alike. Editing a shared group materializes independent formulas. A legacy array formula is read with its full group range. Operations affecting only part of that range raise ValueError. `Range.clear()` on the full range is allowed. Only the anchor can modify or clear a dynamic or spill formula. Writing to a spill cell raises ValueError. Version 1 excludes creation of array groups through the public API. The formula group index is built only on access to `cell.formula` or when an operation requires a group intersection check.
- The streaming reader accepts a `path` or `bytes` and acts as a context manager. The library closes the file opened by path, and the caller retains ownership of bytes. Before reading, provide a `BatchConfig` with 1-based `start_row` and `start_column`, required `end_column`, positive `batch_size` and `metadata`. Version 1 emits only row batches.
  `RowBatch` contains `start_row` and `rows: tuple[tuple[BatchCell, ...], ...]`. It includes up to `batch_size` consecutive rows and every `BatchCell` between the start and end columns, including blank cells and rows. The last batch may be shorter. The stream emits rows from start_row through the last row with a cell in the selected columns, preserving gaps and omitting trailing blank rows. `end_column` limits output and materialization, though the reader still skips XML for cells to the right sequentially.
  Each batch contains immutable `BatchCell` objects implementing the `Cell` read interface. `BatchCell.type` uses the same `CellType`, and mutation raises TypeError. `BatchCell.formula` contains only the expression, `cached_value` and `has_cached_value`, without formula group metadata. With the default `metadata=False`, hyperlinks are read as TEXT without prefetching. With `metadata=True`, the selected sheet's hyperlinks are read before the first batch. A link has type LINK, `value` returns its URL and `link` returns a Link. Late detection of a corrupt or truncated XLSX file raises an error on the next iteration. Previously returned batches remain valid.
- `TableSpec` is a mutable snapshot of all Excel Table parameters, including `headers: list[str] | None`, `header_first_row: bool`, name, style, range, sort key, totals and column formats. `headers` and `header_first_row=True` are mutually exclusive. The header count must match the data width. Create tables alongside data with `write_dataframe(..., table=TableSpec(...))` or `write_matrix(..., table=TableSpec(...))`, or over an existing range with `add_table(range, TableSpec(...))`. With explicit headers, `add_table` treats the range as the data body, creates a header row and shifts the body down. `header_first_row=True` treats the range's first row as existing headers.
  `TableSpec.sort_by` is the sole sort option. Ruxcel sorts body rows stably before creating the Table. Nonblank keys must all be TEXT, NUMBER, DATE, DATETIME or BOOLEAN of a single type. Blanks always come last. Formula, Error, Link and mixed key types raise ValueError. Access an existing Table with `table(name)`, find tables with `tables()` and get the top-left cell through `top_left`.
  `ExcelTable.spec` returns a detached TableSpec. `ExcelTable.apply_spec(spec)` is the only modification method and validates the entire configuration atomically. `totals=None` removes the totals row. An empty totals mapping raises ValueError. `delete()` removes the Table, its data and formatting. Changing the range leaves cells in place. Overlapping another Table, a merge or an occupied totals row raises ValueError. Renaming a Table used as a PivotTable source updates its name in dependent caches. Deleting that Table raises ValueError. The original sortState is preserved. This provides no general-purpose sorting API.
- `Range.clear()` intersecting a Table may clear only its body and leaves its range unchanged. Intersecting the header row, totals row or Table boundary raises `ValueError`. Only `ExcelTable.delete()` removes the Table. Source tables without a body and PivotTable sources follow the [Excel Table contract](#excel-table). Renaming a source updates dependent PivotTable caches. Changing its range, headers or column formats, adding or removing columns or deleting the Table raises `ValueError` before any change.
- The public API does not create PivotTables. Saving an existing Workbook preserves its PivotTables and marks them for refresh the next time Excel opens it.
- The patcher changes only supported OOXML parts in the source XLSX package. It preserves PivotTables and sortState. The API does not guarantee preservation of other unsupported artifacts. Existing style, relationship and package IDs keep their numbers. New IDs and parts are appended only. When adding or removing a supported object, the patcher keeps relationships and `[Content_Types].xml` consistent. Dangling relationships are prohibited. Any inconsistency in the source package causes an error before writing the result.
- Each Workbook IR field has exactly one reader source. On open, calamine supplies cell values. On a sheet without shared formulas, calamine reads expressions. When shared formulas are present, the OOXML adapter reads every expression on that sheet. It expands relative references using actual group members while preserving functions, string literals and names. Otherwise calamine may change a function name while reading an expression or panic when parsing a long name with a numeric suffix. OOXML determines the type and presence of the Formula cache, sheet identity, styles including styled blanks, layout, tables, sortState, PivotTable metadata and the lazy formula group index. Join records only on `(SheetId, row, column)`. The resolved package part URI determines SheetId, independently of sheet order or dense range index.
- Structural operations are supported for PivotTables sourced from an Excel Table. If the source is an ordinary cell range, a structural operation affecting it raises ValueError. Writing values within an unchanged range is allowed and marks the PivotTable for refresh.
- `Workbook.open_template`, `Workbook.open_template_bytes` and `Template.compile(workbook)` compile a Template into an immutable snapshot of the Workbook IR, TemplateIndex and package origin. Rendering returns a new independent Workbook. If compiled from an existing XLSX, the rendered workbook retains its own immutable package origin and is written through the OOXML Patcher.
- Template placeholders use double braces and support names and dotted paths. Only `root` is available outside a block. Inside repeating rows, refer to item fields explicitly as `item.name` and shared fields as `root.total`. The Template Engine does not compute values from collection items. Each marker occupies its own nonempty row and disappears on render. Nested and overlapping blocks are prohibited. An empty collection removes the block. Missing paths and invalid repeating rows cause errors. Extra context keys are ignored.
  Repetition is limited to rows or contiguous groups of rows. Arbitrary rectangular regions cannot repeat. A repeated region cannot intersect a merge or Excel Table. It can contain a Link, in which case copying a row copies the display value and relationship. In text interpolation, `None` becomes an empty string, `bool` becomes `TRUE` or `FALSE` and `date` and `datetime` become ISO-8601 strings. Use `{{{{` and `}}}}` for literal braces.
- A cell with one placeholder receives a typed replacement. A placeholder inside text uses string interpolation. Formula placeholders are disabled by default. When enabled, a placeholder is allowed only outside an Excel string literal. A scalar becomes a safe Excel literal. Only Formula can supply raw formula syntax. A placeholder inside an Excel string literal or malformed syntax raises ValueError. Rendering raises ValueError if a formula is inside or below a repeating block or references its rows.
- Link template values accept a URL and optional display text. Writing an ordinary value to a Link cell or clearing it removes the relationship. Sorting moves the Link with its cell.
- When repeating rows, `Template.render` copies values, styles, row heights, borders and number formats. A generated or modified Workbook requests formula recalculation the next time Excel opens it. The library neither recalculates cached values nor guarantees they are current. This also applies to `render({})` without substitutions. Opening and saving without edits preserves calculation settings. Explicitly rewriting the previous value or unfreezing panes may request recalculation.
- New workbooks use the 1900 date system. Existing workbooks retain their 1900 or 1904 date system. The reader identifies DATE and DATETIME only from recognized Excel date/time number formats. Serial 60, time-only values, durations (`[h]:mm`) and values outside Python's range remain NUMBER. Fractional seconds round to microseconds. The fictitious date 1900-02-29 is never represented as a Python date. Naive datetimes are interpreted as UTC and converted to the Workbook time zone before writing. Aware datetimes are also converted to that time zone.
- Public errors use standard TypeError, ValueError and OSError. A warning identifies unsupported artifacts. An error for invalid public input identifies the operation and, where applicable, the sheet and address or range. Invalid input must never cause a Rust panic. Validate addresses, ranges, sheet and Table names, formula size and Worksheet bounds before modifying the Workbook.
  `OpenOptions` combines Workbook opening settings, including warnings and `LoadLimits`. Default limits are 100 MiB for the compressed XLSX, 1 GiB for uncompressed parts, a compression ratio of 100:1 and XML depth of 128. Users can raise limits for trusted files but cannot disable checks entirely. Exceeding a limit when opening a Workbook raises `OSError` before materialization. `scan_batches` uses [staged checks](#streaming-limit-checks).
- Compatibility checks cover controlled templates and regression files, including values, formulas, styles, merges, dimensions, tables, sortState and PivotTable preservation.

## Scope and acceptance matrix

| Capability | Create | Read | Edit | Render | Limitation and acceptance check |
|---|---:|---:|---:|---:|---|
| Workbook, cells, styles, layout, Range | ✓ | ✓ | ✓ | ✓ | A bytes round trip through the public API checks values, formulas, styles, merges and dimensions |
| Excel Table | ✓ | ✓ | ✓ | ✓ | A fixture checks the range, headers, totals, style and physical row order specified by TableSpec |
| Conditional formatting | — | preserve | preserve | preserve | Rules survive without an API to read, create or change them |
| PivotTable and sortState | — | ✓ | preserve | preserve | An existing XLSX retains its parts and requests refresh. PivotTable creation and editing are excluded |
| Template | — | via Workbook.open_template | — | ✓ | A controlled template fixture checks typed replacement, interpolation, blocks and context errors |
| Batch / DataFrame / Arrow / buffer | ✓ | — | — | — | A fixture checks scalar mapping, limits, extras and the input snapshot |
| Streaming reader | — | ✓ | — | — | A RowBatch fixture checks gaps, metadata and resource closure |
| Unsupported OOXML | — | warning | best-effort | best-effort | No guarantee of preserving charts, slicers, ActiveX, external connections or drawings |

### Possible feature after v1

- A public API to read, create and modify conditional formatting rules,
  ranges, formulas and visual styles. Version 1 preserves rules unchanged.

## Implementation Requirements

- Use `uv` to manage the Python environment and dependencies and run project
  tools, `maturin` to build and locally install the Python package with its
  Rust extension and build wheels, and `PyO3` for bindings between the Python
  API and the Rust core.
- Follow Clean Architecture. Dependencies point from external adapters toward
  the application and domain layers. The Workbook IR and domain logic must
  remain independent of PyO3, file I/O and specific reader or writer backends.
  Define Python ports with narrow `Protocol` interfaces and wire dependencies
  in the composition root. Maintain layer boundaries when optimizing the Rust
  core.
- Maximizing performance is the highest priority for Rust code. Verbose code
  and more complex internals are acceptable when they deliver proven gains.
  Brevity must not constrain such optimization. Preserve correctness, public
  contracts and agreed operation semantics.
- Every Rust optimization must work and have supporting evidence. Correctness
  checks must confirm equivalent results, including significant edge cases.
  Reproducible benchmarks must compare the baseline and optimized variants
  in release builds with identical representative data and environments.
  Record commands, data, tool versions, conditions and repeated time and/or
  memory measurements appropriate to the optimization goal, including any
  trade-offs found. Keep the checks and benchmarks in the repository.
  Acceptance requires evidence of correctness and measurable gains.
  An assumed speedup is insufficient.
- For Git commits, follow repository instructions and the owner's explicit
  directions in the current session. This rule does not apply to
  `Workbook.commit()`.

## Testing Decisions

- The primary and highest-level test boundary is the public Python Workbook API. A test creates or opens a Workbook, performs public operations, saves to bytes, reopens those bytes and checks the observable Excel model. This keeps tests independent of OperationLog and IR internals.
- Small behavior tests cover the single-alias rule, time zone normalization, full clearing, clearing merged cells, semantic formats, RGB normalization of theme, indexed and tinted colors, invalid Style values, `Style` with `UNSET`, immutable `Style.apply`, `KeyError` for a missing named style, combining `write()` with `set_named_style()` and an invalid matrix shape.
- Batch tests cover Table sorting during matrix and DataFrame writes, SortKey by header name and index, Arrow scalar conversion, nulls, the absence of each optional extra, overlapping lazy Range style blocks and Worksheet limit violations.
- Round-trip fixtures cover controlled XLSX files with styles including row and column styles, dimensions, formulas, tables, sortState and PivotTables. The PivotTable fixture verifies part preservation and a refresh request after saving.
- Created and edited files require independent automated ZIP/XML verification. Package parts must exist, content types and relationships must be consistent and no relationships may dangle. Run the same key scenarios through the new workbook writer and the OOXML Patcher, including a no-op open/save and repeated saves.
- For release acceptance, manually open created and edited fixtures in desktop Excel. Check for the absence of a repair dialog, formula recalculation, PivotTable refresh and preservation of tables, styles, merges and dimensions. Record each result in the release checklist.
- A separate Excel fixture for `insert_rows` records actual desktop Excel behavior for merged ranges, hyperlinks and frozen panes when inserting before, inside and after the affected range. The implementation must match the fixture. Record results in the release checklist.
- Template tests cover typed replacement, interpolation, dotted paths, missing keys, ignored extra keys, repeating groups of rows and safe substitution of formulas and links.
- Streaming tests verify that `scan_batches` is a closable read-only iterator that builds no Workbook IR. It emits only rectangular `RowBatch(start_row, rows)` objects, applies 1-based start and end columns to output, preserves blank cells and gaps between relevant rows, omits trailing blank rows and avoids materializing values beyond the end column. It returns Formula as an expression with an optional cached value and no formula group metadata. It closes the resource on early exit.
  Check both metadata modes separately, covering TEXT without prefetch and LINK with a URL when `metadata=True`. Also cover a distant row with cells only to the right of the end column. Cell read tests verify lazy loading of number formats and formula group metadata. Record peak memory and first-row latency for control fixtures.
- Record peak memory and time baselines for WriteBlock and materialization on controlled fixtures. Set no numerical limit until reproducible measurements exist. Changes must not regress a recorded baseline without documented justification.
- Before measuring, complete code changes and installed API verification,
  then run the automated row insertion comparison.
  [Manual acceptance](desktop-excel-checklist.md) is separate. Internal
  baselines are part of overall acceptance. Paired comparisons and
  optimization may follow acceptance. If a check reveals a contract violation,
  fix and recheck the affected area before measuring the current revision.

## Out of Scope

- Complete OOXML round trips or byte-for-byte preservation of arbitrary XLSX packages.
- Preserving or creating charts, slicers, ActiveX controls, external connections and unsupported drawings.
- Creating, reading or modifying images and substituting images in templates.
- Creating, modifying or applying Excel Table filters.
- Creating, reading, modifying or saving defined names and data validation.
- Creating or modifying PivotTables through the public API.
- Arbitrary rectangular repeating template regions.
- Evaluating formulas in the library.
- Formulas in repeating template rows.
- Reader support for formats other than XLSX as a guarantee of round-trip editing.

## Further Notes

- Add lower-layer unit tests only when a bytes round trip through the public API cannot isolate a failure.
