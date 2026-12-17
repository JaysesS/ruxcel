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

## API Reference

- [Workbook.open_read_bytes](../api.md#ruxcel.Workbook.open_read_bytes)
- [Workbook.open_read](../api.md#ruxcel.Workbook.open_read)
- [Cell.type](../api.md#ruxcel.Cell.type)
- [Cell.number](../api.md#ruxcel.Cell.number)
