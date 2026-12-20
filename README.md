![Excel files, from Python. A stack of Excel sheets with 24 in B2.](https://raw.githubusercontent.com/JaysesS/ruxcel/main/agent_docs/tasks/readme/variants/assets/cover.svg)

# Ruxcel

Create, read and edit XLSX workbooks in Python with a Rust engine.

![Python 3.12+ · MIT · PyPI pending](https://raw.githubusercontent.com/JaysesS/ruxcel/main/agent_docs/tasks/readme/variants/assets/status.svg)

[Quickstart](#quickstart) · [Guides](#guides) · [API Reference](#api-reference)

## Quickstart

To install from source, clone the [Ruxcel repository](https://github.com/JaysesS/ruxcel).
You'll need Python 3.12+ and Rust (tested with Rust 1.88).
Activate a virtual environment and run this from the repository root.

```sh
python -m pip install .
```

### Write your first bug report

How much coffee does it take to fix a bug? Run this script in an empty directory to create `bugs.xlsx`.

```python
from ruxcel import Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
rows: list[list[str | int]] = [
    ["Bug", "Reports", "Coffees"],
    ["Off by one", 24, 48],
    ["CSS gremlin", 18, 36],
    ["Haunted CI", 32, 96],
]
sheet.write_matrix("A1", rows)
book.save("bugs.xlsx")
```

**bugs.xlsx** · Bugs

| Bug | Reports | Coffees |
| :--- | ---: | ---: |
| Off by one | **24** | 48 |
| CSS gremlin | 18 | 36 |
| Haunted CI | 32 | 96 |

Open the **Bugs** sheet. Cell **B2** contains 24 reports of an off-by-one error. Fixing them took 48 coffees.

## Guides

- [**Read a workbook.**](https://github.com/JaysesS/ruxcel/blob/main/docs/guides/read.md) Open a report with `Workbook.open_read()` to inspect cells without editing the file.
- [**Edit a copy.**](https://github.com/JaysesS/ruxcel/blob/main/docs/guides/edit.md) Use `Workbook.open_edit()` and save to a new path. Editing is best-effort. Review warnings for unsupported Excel features.
- [**Render a template.**](https://github.com/JaysesS/ruxcel/blob/main/docs/guides/templates.md) Compile a workbook once with `Template.compile()` and render a fresh report for each team.

Ruxcel prioritizes fast XLSX creation. It keeps workbook data in memory so you can return to earlier rows, edit them and save again, even after writing in batches. Large sheets can use more memory than streaming writers. See [Benchmarks](https://github.com/JaysesS/ruxcel/blob/main/benchmarks/README.md) for the measurement protocol and results.

### Data integrations

Pass a table to `sheet.write_dataframe("A1", frame)`. Choose the extra for your data source when installing from the checkout.

| Source | Install |
| --- | --- |
| pandas DataFrame | `python -m pip install ".[pandas]"` |
| Arrow Table or RecordBatch | `python -m pip install ".[arrow]"` |
| Polars DataFrame | `python -m pip install ".[polars]"` |

## API Reference

Explore the [Python signatures](https://github.com/JaysesS/ruxcel/blob/main/ruxcel.pyi) and [runnable examples](https://github.com/JaysesS/ruxcel/tree/main/examples). Hosted docs pending.

## Contributing

From the repository root, use [uv](https://docs.astral.sh/uv/) to set up a development environment.

```sh
uv sync --locked --group docs
make test
make docs
uv build
```

See the [contributor guide](https://github.com/JaysesS/ruxcel/blob/main/.github/CONTRIBUTING.md) for setup and packaging, the [Makefile](https://github.com/JaysesS/ruxcel/blob/main/Makefile) for checks and the [build configuration](https://github.com/JaysesS/ruxcel/blob/main/pyproject.toml) for dependencies. Ruxcel is available under the [MIT license](https://github.com/JaysesS/ruxcel/blob/main/LICENSE).
