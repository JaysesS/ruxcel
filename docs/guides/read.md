# Read

Read a product name and a numeric quantity from XLSX bytes. This is useful
when another application gives you a workbook in memory.

Save this example as `read.py` and run `python read.py`. The script creates
sample data in memory with `to_bytes()`. If you already have XLSX
bytes, pass them directly to `Workbook.open_read_bytes`.

```python
--8<-- "read.py"
```

The script prints `Pencils in stock = 12`. The `value` property gives you a
string, even for a numeric cell. Check `type` before using `number` in a
calculation. A text cell containing the digits `12` would fail this check.

For a workbook on disk, use `Workbook.open_read("stock.xlsx")`. Both methods
return a read-only workbook. Select a worksheet by its name.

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

Use a context manager to release the input when you stop early. The following
example raises only the compression ratio limit for a trusted workbook.

```python
import ruxcel as xl

config = xl.BatchConfig(end_column="B", batch_size=1000)
limits = xl.LoadLimits(max_compression_ratio=200)
with xl.scan_batches("stock.xlsx", sheet="Stock", config=config, load_limits=limits) as batches:
    for batch in batches:
        for row in batch.rows:
            print(row[0].value, row[1].value)
```

Pass a path when you need one sequential pass over a sheet. The scanner
reads from an open file and keeps its initial length as the input boundary.
Keep that file unchanged until the scan ends. Replacing the path after the
first batch leaves the scanner reading the original file. Editing the same
file in place can affect later reads.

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

The following measurements cover one specific workload in Ruxcel 0.1.0
build `73d0f95c9654` on Linux x86_64 with CPython 3.14.0. The machine had
39.0 GiB RAM, 29.5 GiB available at the start. The scan read 2,000 rows
of 20 numbers each and checked the same values as ordinary reading.
The second sheet contained either a single cell or that cell plus 12 MiB
of uncompressed XML whitespace. The files occupied 0.11 and 12.11 MiB.
All rows below use a path and show medians of five processes. The peak
includes the Python process. The first row includes opening the source.

| XLSX | Method | First row | Full pass | Peak RSS |
|---|---|---:|---:|---:|
| 0.11 MiB | `open_read` | 207.63 ms | 306.77 ms | 41.50 MiB |
| 0.11 MiB | 1,000 rows per batch | 35.28 ms | 89.81 ms | 46.72 MiB |
| 12.11 MiB | `open_read` | 256.35 ms | 346.30 ms | 81.34 MiB |
| 12.11 MiB | 1 row per batch | 0.60 ms | 84.62 ms | 31.48 MiB |
| 12.11 MiB | 1,000 rows per batch | 35.84 ms | 86.26 ms | 46.70 MiB |
| 12.11 MiB | 1,000 rows with metadata | 48.00 ms | 100.60 ms | 46.71 MiB |

On the smaller file the 1,000-row batch used more memory than ordinary
reading. On the larger file, passing bytes instead of a path raised the
peak for that batch size to 69.90 MiB. Shared strings, XML structure,
compression and retained rows all affect memory use. Measure your own
workload before choosing a batch size. File size alone cannot predict
whether a workbook fits in memory. Keep the default limits unless you
have a trusted input and understand which resource it needs.

## API Reference

- [scan_batches](../api.md#ruxcel.scan_batches)
- [LoadLimits](../api.md#ruxcel.LoadLimits)
- [Workbook.open_read_bytes](../api.md#ruxcel.Workbook.open_read_bytes)
- [Workbook.open_read](../api.md#ruxcel.Workbook.open_read)
- [Cell.type](../api.md#ruxcel.Cell.type)
- [Cell.number](../api.md#ruxcel.Cell.number)
