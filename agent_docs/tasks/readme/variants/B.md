<p align="center">
  <img src="assets/sheets.svg" alt="B2 highlighted on the Bugs worksheet" width="290">
</p>

<h1 align="center">Ruxcel</h1>

<p align="center"><strong>Excel files, from Python.</strong><br>
Create, read and edit XLSX workbooks with a Rust engine.</p>

<p align="center"><img src="assets/status.svg" width="282" alt="Python 3.12+ · MIT · PyPI pending"></p>

<p align="center">
  <a href="#quickstart">Quickstart</a> ·
  <a href="#guides">Guides</a> ·
  <a href="#api-reference">API Reference</a>
</p>

## Quickstart

With Python 3.12+ and Rust installed, run this from the repository root in an active virtual environment.

```sh
python -m pip install .
```

Run in an empty directory. The script saves a bug report with a coffee count in `bugs.xlsx`.

```python
from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
rows = [
    ["Bug", "Reports", "Coffees"],
    ["Off by one", 24, 48],
    ["CSS gremlin", 18, 36],
    ["Haunted CI", 32, 96],
]
sheet.write_matrix("A1", rows)
book.save("bugs.xlsx")
```

**bugs.xlsx** · Bugs · **B2** holds the 24 reports for “Off by one”.

| Bug | Reports | Coffees |
| :--- | ---: | ---: |
| Off by one | **24** | 48 |
| CSS gremlin | 18 | 36 |
| Haunted CI | 32 | 96 |

## Guides

<details>
<summary><strong>Read a cell</strong> · Check the report count</summary>

```python
from ruxcel import Workbook

book = Workbook.open_read("bugs.xlsx")
sheet = book.worksheet("Bugs")
print(sheet.cell("B2").number)  # 24.0
```

</details>

<details>
<summary><strong>Edit a workbook</strong> · Fix the off-by-one error</summary>

The ticket numbers ran from 0 to 24. That's 25 reports. Save a copy and review warnings because editing is best-effort.

```python
from ruxcel import Workbook

book = Workbook.open_edit("bugs.xlsx")
sheet = book.worksheet("Bugs")
sheet.write("B2", number=25)
book.save("revised.xlsx")
```

</details>

<details>
<summary><strong>Render a template</strong> · Reuse the same layout</summary>

Compile the workbook once with `Template.compile()` and call `render()` with a different context for each report. See the [template example](../../../../examples/templates.py).

</details>

<details>
<summary><strong>Export data</strong> · pandas, Arrow and Polars</summary>

Use `write_dataframe()` for a DataFrame, Arrow Table or RecordBatch. From the repository root, install the extra you need.

- pandas — `python -m pip install ".[pandas]"`
- Arrow — `python -m pip install ".[arrow]"`
- Polars — `python -m pip install ".[polars]"`

</details>

## API Reference

[Python signatures](../../../../ruxcel.pyi) · [Examples](../../../../examples/) · Hosted docs pending

## Contributing

Run `uv sync --locked --group docs` to prepare your environment. Use `make test` to run the tests, `make docs` to build the guides and `uv build` to build a wheel and source distribution.

[Build commands](../../../../Makefile) · [MIT license](../../../../LICENSE)
