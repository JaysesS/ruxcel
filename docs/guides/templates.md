# Templates

Turn a single order layout into a workbook with one row per item.
Save the example as `templates.py` and run `python templates.py` in an empty
directory.

```python
--8<-- "templates.py"
```

In `order.xlsx`, **A1** reads **Order for Ada**. Rows **3** and **4** contain
the two products. Here is how the template produces those rows.

- `root.customer` looks up a value in the context passed to `render`.
  The surrounding words make the result a text label.
- `{{#items}}` and `{{/items}}` each occupy a row of their own. The markers
  disappear, and the rows between them repeat once per item. An empty list
  removes the whole block.
- `item.quantity` refers to the current item. Its placeholder fills the
  entire cell, so the quantity remains a number.

Compile the layout once. Each call to `render` creates an independent workbook.
Omitting a required key raises `ValueError`. Keep repeating rows clear of
merged cells and Excel tables. If the order needs a total, compute it in
Python and pass it in the context.

## API Reference

- [Template.compile](../api.md#ruxcel.Template.compile)
- [Template.render](../api.md#ruxcel.Template.render)
