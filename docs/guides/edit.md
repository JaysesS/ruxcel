# Edit

Update a stock count from 12 to 15 and keep the original workbook for comparison.

Save this example as `edit.py` and run `python edit.py` in an empty directory.
The first block creates `sample.xlsx`. Both output files will be replaced if
you run the script again.

```python
--8<-- "edit.py"
```

In `revised.xlsx`, **B1** contains **15**. The script reopens both workbooks
to check that the original count in `sample.xlsx` is still **12**.

For your own workbook, use the block from `Workbook.open_edit` through
`save`. Adjust the paths, sheet name and cell address to match your data.

Editing is best effort. Ruxcel warns about unsupported workbook features
when it detects them. Save to a separate path and check the result in Excel
before replacing the original, especially if it contains charts or drawings.

## API Reference

- [Workbook.open_edit](../api.md#ruxcel.Workbook.open_edit)
- [Worksheet.write](../api.md#ruxcel.Worksheet.write)
- [Workbook.save](../api.md#ruxcel.Workbook.save)
