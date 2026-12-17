# Create

Build a stock list with a bold header and prices that show two decimal
places. Keep prices numeric so you can use them in calculations.

Save this example as `create.py` and run `python create.py` in an empty directory.

```python
--8<-- "create.py"
```

In `inventory.xlsx`, the header fills **A1:C1**. The first product starts at
**A2**, the upper-left corner of the matrix. Each input row must have the
same number of values.

The number format changes how Excel displays the price in **C2** to **0.50**.
The stored number remains **0.5**. Use `patch_style` to change just the fields
you specify, such as the font weight or number format.

## API Reference

- [Worksheet.write_row](../api.md#ruxcel.Worksheet.write_row)
- [Worksheet.write_matrix](../api.md#ruxcel.Worksheet.write_matrix)
- [Range.patch_style](../api.md#ruxcel.Range.patch_style)
