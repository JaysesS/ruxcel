# <img src="assets/mark.svg" alt="" width="34" height="34" align="top"> Ruxcel

**Excel files, from Python.** Write, read and edit XLSX workbooks with a Rust engine.

<img src="assets/status.svg" width="282" alt="Python 3.12+ · MIT · PyPI pending">

[Quickstart](#quickstart) · [Guides](#guides) · [API Reference](#api-reference)

[![The 24 in the first data row of create.py becomes cell B2 in bugs.xlsx.](assets/preview.svg)](assets/preview.svg)

**One bug. 24 reports. 48 coffees.** Follow the number `24` from a Python list to cell **B2** in Excel.

## Quickstart

With Python 3.12+ and Rust installed, run this from the repository root in an active virtual environment.

```sh
python -m pip install .
```

Run the following script in an empty directory. One call to `write_matrix()` fills all 12 cells in `bugs.xlsx`.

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

**bugs.xlsx** · Bugs · A1:C4

| Bug | Reports | Coffees |
| :--- | ---: | ---: |
| Off by one | **24** | 48 |
| CSS gremlin | 18 | 36 |
| Haunted CI | 32 | 96 |

The header takes the first row. The second value in the first data row lands in **B2**.

## Guides

### Read the count

Open the file you just saved. The report count is a number, so reading it returns `24.0`.

```python
from ruxcel import Workbook

book = Workbook.open_read("bugs.xlsx")
sheet = book.worksheet("Bugs")
print(sheet.cell("B2").number)  # 24.0
```

### Fix the bug in the bug report

Someone numbered the tickets from 0 to 24. Save the corrected count in a new file to keep the original intact.

```python
from ruxcel import Workbook

book = Workbook.open_edit("bugs.xlsx")
sheet = book.worksheet("Bugs")
sheet.write("B2", number=25)
book.save("revised.xlsx")
```

Editing is best-effort. Check for warnings about unsupported workbook features before replacing an original.

### Reuse the layout

Compile a workbook with `Template.compile()`. Pass a fresh context to `render()` for each report. See [templates.py](../../../../examples/templates.py).

### Start with a DataFrame

`sheet.write_dataframe("A1", frame)` writes column headers and data. Install the extra for your input from the repository root.

| Python input | Extra |
| --- | --- |
| pandas DataFrame | `.[pandas]` |
| Arrow Table or RecordBatch | `.[arrow]` |
| Polars DataFrame | `.[polars]` |

For example, use `python -m pip install ".[pandas]"` for pandas.

## API Reference

[Browse the type stubs](../../../../ruxcel.pyi) or [run another example](../../../../examples/). Hosted docs pending.

## Contributing

From the repository root, use [uv](https://docs.astral.sh/uv/) to set up a development environment.

```sh
uv sync --locked --group docs
make test
make docs
uv build
```

See the [Makefile](../../../../Makefile) for checks and the [build configuration](../../../../pyproject.toml) for dependencies. Ruxcel is available under the [MIT license](../../../../LICENSE).
