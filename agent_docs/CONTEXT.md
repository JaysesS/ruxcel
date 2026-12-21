# Ruxcel

Ruxcel is a Python library with a Rust core for creating, reading and editing
Excel workbooks on a best-effort basis. The public API is independent of the
reader and writer backends.

## Language

### Workbook

An Excel workbook with explicit worksheets and shared settings. It has no
implicit active sheet. Avoid calling it a file or document.

### ReadWorkbook

An immutable view of an open Excel workbook for reading cells and worksheets.

### Worksheet

An explicitly selected sheet in a Workbook. It owns cell and range operations.
Avoid calling it a page.

### Workbook IR

Ruxcel's intermediate representation of a Workbook, independent of the OOXML
reader and writer. Avoid the term “backend model.”

### Best-effort edit

Editing supported parts of an existing XLSX package after reading it. Ruxcel
preserves Pivot tables and sortState. It warns about unsupported OOXML artifacts
when opening the package and offers no compatibility guarantees for them. The
warning is on by default and can be disabled through the open options.

### Formula

Immutable cell content consisting of an Excel expression and an optional cached
value. A missing cache differs from an empty string. A cached value may be stale
and cannot itself be a Formula or Link.

### Link

A cell containing a URL or internal Excel reference with optional display text.
When the display text is absent, the cell displays the URL.

### Cell read view

A lazy view of a cell. `value` always returns the original string content.
The `type` property and the appropriate typed accessor, such as `date`,
`datetime` or `formula`, read only the required metadata.

### Formula group

A related set of cells in an Excel array or dynamic spill formula. A legacy
array group can only be cleared in full. A dynamic formula can only be changed
through its anchor. Shared formulas expand into independent formulas on edit
and have no separate public Formula type.

### BatchCell

An immutable, independent read view of a Cell returned by the streaming reader.
It has no connection to the Workbook IR. With `BatchConfig.metadata=True`, a
hyperlink is reported as LINK. Otherwise it is TEXT. A Formula exposes its
expression and cached value without formula group metadata.

### RowBatch

A rectangular batch from the streaming reader. It contains the starting row
number and a tuple of rows of BatchCell values within the selected columns.
The stream preserves blank gaps and omits trailing blank rows.

### WriteBlock

An immutable snapshot of a rectangular batch write in the Workbook log.
The entire block materializes on the first overlapping Cell read, on any
overlapping mutation or before commit or serialization. Avoid the terms
“lazy cell write” and “partial block.”

### Date system

The convention for converting Excel serial dates. New Workbooks use the 1900
system. Existing Workbooks retain their original 1900 or 1904 system. Python
dates cannot represent Excel's fictitious 1900-02-29. The default time zone
is UTC. Ruxcel treats naive datetimes as UTC and converts aware datetimes to
the Workbook time zone before writing.

### Style

An immutable formatting value object. Fields on `Style` and its nested
components can be `UNSET` to leave them unchanged in a patch. `cell.style`
returns the complete direct Style with Excel defaults and no `UNSET` fields.
It excludes visual effects from Table styles and conditional formatting.
`Style.apply(patch)` returns a new Style using the same recursive rules.
An empty `Style()` has no effect only when used as a patch. Full replacement
always applies a style. Use `Style.default()` to reset it.

Only a Cell supports reading a style. A Range supports applying styles.
Internal storage and StyleId are private. V1 supports font, fill, border,
alignment and number format. Protection is outside its scope.

`Color` is an immutable value object for style colors. Ruxcel preserves theme,
indexed, tint and other fields that users cannot edit in an existing XLSX
until the corresponding style field is replaced. It reads theme, indexed
and tinted colors as RGB. A patch that leaves the color untouched preserves
the original representation. Calling `set_style` or reapplying a Style
materializes the color as RGB. Row and column styles survive a round trip
and have no public API.

`Color.hex("#RRGGBB")`, `Color.rgb(r, g, b)` and `Color.rgba(r, g, b, a)`
normalize opaque colors to `#RRGGBB`. Excel cell styles cannot preserve
transparency, so Ruxcel rejects non-opaque alpha values. Style color fields
accept `Color`. The library accepts a nonempty Excel format string for
`number_format` without parsing it.

### Conditional formatting

Existing XLSX rules are preserved unchanged and do not affect `cell.style`.
V1 provides no API for reading, creating or changing rules. Public support for
managing them is a priority after v1.

### Named Style

A Style in the immutable registry supplied to `Workbook.new` or
`Workbook.open_edit`. Applying it fully replaces the style of a Cell or Range.
Ruxcel does not serialize it as an Excel Cell Style or track its name on the
cell after application. ReadWorkbook and Template have no registry. A missing
registry or unknown name raises `KeyError` before any change.

### Style block

A deferred rectangular `Range.set_style` or `Range.patch_style` operation in
the OperationLog. Blocks preserve call order. Individual cells remain
unmaterialized until a specific cell is read, `commit()` runs or serialization
begins. Ruxcel then combines the blocks into final regions. XLSX stores the
style of each cell because a Range has no style of its own.

### Clear

Removal of a cell or all Worksheet contents, including applied styles.
`Worksheet.clear()` clears a Worksheet and `Worksheet.cell(address).clear()`
clears one cell. Clearing a cell in a merged range first unmerges that range.
Clearing a Worksheet also removes its Tables, freeze panes and dimensions.
Where `Range.clear()` overlaps an Excel Table, the range must stay inside the
body and exclude the header, totals and Table boundary.

### Blank

An empty cell value that retains the cell's style. Clear removes both value
and style.

### Template

An immutable snapshot of the Workbook IR and TemplateIndex created by
`Workbook.open_template(...)` or `Template.compile(workbook)`. Each render
returns an independent Workbook.

### Excel Table

A native Excel table with a name, range and metadata. It can be created alongside
a DataFrame or over an existing populated range.

### Body

The data rows of an **Excel Table**, excluding the header and totals row if
present. A row containing only **Blank** values belongs to the body.

### Template context

The data used to render a Template. Missing keys and invalid repeating rows
cause errors. Extra keys are ignored. Shared values are accessible only through
`root` and the current block element through `item`.

### Repeating rows

Adjacent Template rows copied once per collection element at render time.
The markers `{{#name}}` and `{{/name}}` delimit the block. Each field names
its scope explicitly, as in `{{ item.name }}`. A block cannot overlap a merged
range or an Excel Table. Each Link is copied with its relationship.

### Pivot table

An interactive Excel summary that aggregates data by fields and categories.
Ruxcel preserves existing Pivot tables on edit and requests a refresh the next
time Excel opens the Workbook. It cannot create new Pivot tables.

### Pivot source

The Excel Table or cell range supplying a Pivot table. Structural changes are
supported only for Excel Table sources. Renaming a source Table updates dependent
Pivot caches. Dependencies prevent deletion and changes to the range, headers,
column formats or set of columns.

### Sort state

The OOXML sorting metadata of an Excel Table. Ruxcel preserves the original
sortState when editing an existing Workbook.

### In-memory I/O

Reading a Workbook from bytes and saving it to bytes without a temporary file.

## Benchmarks

### Benchmark scenario

A reproducible **Workbook** operation with a specified input, observable result,
measurement boundaries and correctness check.

### Paired benchmark

A comparison of Ruxcel with one Python library in one **benchmark scenario**.
Only semantically equivalent variants contribute to the combined result.

### Internal baseline

Initial Ruxcel measurements in a fixed **benchmark scenario** used to assess
changes to the library itself.

### Optimization attempt

A test of one hypothesis for improving a specific part of Ruxcel relative to
the **internal baseline**. Repeated measurements of the same variant count
as one attempt.
