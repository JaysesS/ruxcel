---
title: Read a workbook
intro: "Open the report in read-only mode. Read a number from B2 and text from A3."
result: "The script prints 24.0 and “CSS gremlin”. Cell.number returns a float. Cell.value returns text."
api: [Workbook.open_read, Worksheet.cell, Cell.number, Cell.value]
---

## Text and Boolean values in existing files

The following rules apply when opening a workbook, rendering a template
or scanning batches.

- A cell stored as `t="str"` without a formula keeps its text, including
  leading zeros, surrounding spaces and a leading `=`. A date format does
  not convert `0012` to a date. An empty `<v/>` gives `CellType.TEXT` with
  `value == ""`. A missing `<v>` gives `CellType.EMPTY`. Both have the
  same string value. Only the explicit text extends the batch scan.
- In a Boolean cell (`t="b"`), `false` and `0` give `cell.boolean == False`
  and `cell.value == "FALSE"`. The values `true` and `1` give `True` and
  `"TRUE"`. Ruxcel ignores ASCII letter case and surrounding spaces, tabs,
  carriage returns and line feeds. An empty or missing value gives a blank
  cell and keeps the style.
- A formula with a Boolean result stays a formula. Its `cached_value` is a
  Python `bool` on `cell.formula` and the string `"0"` or `"1"` on
  `BatchCell`. An explicit empty result is `""`. When the result is absent,
  `has_cached_value` is false, `Formula.cached_value` is `None` and
  `BatchCell.cached_value` raises `TypeError`.

An invalid Boolean value or cache, such as `yes`, raises `OSError` when
opening a workbook. In a batch scan, only selected rows and columns undergo
this value check. Requesting the affected batch raises `ValueError` with the
sheet and cell address. The scan ends and earlier batches remain usable.

## Read rows in batches

Use a context manager to release the input when you stop early. Call [scan_batches](../api.md#ruxcel.scan_batches) with a path, sheet name and BatchConfig. Each batch contains a starting row and a tuple of rows.

Pass a path when you need one sequential pass over a sheet. The scanner
reads from an open file and keeps its initial length as the input boundary.
Avoid editing the file in place because changes can affect later reads.
If the path points to a different file after the first batch, the active
scanner continues reading the original file. A new scan reads the new file.

On Windows, `Path.replace()` can raise `PermissionError` when the destination
is open. For portable code, exit the `with` block before replacing the file.

You can also pass XLSX bytes. This keeps a separate copy of the input.
Both forms may need the workbook's shared strings before the first row.
To bound the memory used by returned rows, process each batch before
requesting another and release any references you no longer need. Choose
`Workbook.open_read()` for repeated lookups by address across the workbook.

Omitting `load_limits` or passing `None` uses
the same inclusive defaults as opening a workbook. These allow 100 MiB of
input, 1 GiB across unpacked parts, a compression ratio of 100 to 1 per
part and 128 XML levels. The first `next()` checks the input size and all
declared ZIP sizes and ratios, including unselected sheets.

Actual sizes, ratios and XML depth are checked during reading. With
`metadata=True`, a preliminary hyperlink scan reads the entire selected
sheet before returning any rows. Otherwise a limit can be hit in a later
batch. That `next()` raises `OSError` and ends the scan without returning a
partial batch. Earlier batches remain usable. XML beyond the selected
columns still counts toward depth. Unread XML on other sheets is unchecked.

## Choose how to read a workbook

Use `open_read` for repeated lookups across sheets. Use `open_edit` if you
need to save changes to the original workbook. For one pass over selected
columns, try `scan_batches` with a path. A small batch can deliver the first
row earlier. If you need hyperlink metadata, allow for a pass over the
selected sheet before you receive that row.
