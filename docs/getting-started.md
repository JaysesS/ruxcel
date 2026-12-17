# Getting Started

Create a workbook with one product and its stock count, then read it back
to check that the count is a number.

## Install Ruxcel

Use Python 3.12 or later. To install Ruxcel from PyPI, run

```bash
pip install ruxcel
```

If you are using a local build before the package is available on PyPI,
replace `ruxcel` in the command with the path to the `.whl` file for your
Python version and platform.

## Save your first workbook

In an empty directory, save the following as `getting_started.py`.
Running it again replaces `stock.xlsx` in the current directory.

```python
--8<-- "getting_started.py"
```

Run the script in the same environment.

```bash
python getting_started.py
```

The script finishes silently when both checks pass. Open `stock.xlsx` and
look at the **Stock** worksheet. Cell **A1** contains **Pencils** and **B1**
contains **12**. Each address combines a column letter with a row number.

Next, [create a formatted stock list](guides/create.md) with multiple rows.
See [Workbook.new](api.md#ruxcel.Workbook.new),
[Worksheet.write](api.md#ruxcel.Worksheet.write) and
[Workbook.save](api.md#ruxcel.Workbook.save) for the method signatures.
