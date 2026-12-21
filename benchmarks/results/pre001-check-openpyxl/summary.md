# W1 · pre001-check-openpyxl · check

Ruxcel 0.1.0 and openpyxl 3.1.5, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
Temporary files go in target/benchmark-cache. Write time includes temporary file I/O.

These runs do not contribute to the final statistics.

| Profile | Rows | Library | Mode | ms | Peak RSS, MiB | XLSX, bytes | Outcome |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.470 | 31.40 | 6030 | ok |
| numbers | 16 | openpyxl | normal | 10.094 | 34.14 | 5880 | ok |
| numbers | 16 | openpyxl | write_only | 13.325 | 34.17 | 5862 | ok |
| numbers | 16 | ruxcel | chunks | 1.869 | 31.30 | 6031 | ok |
| repeated | 16 | ruxcel | matrix | 2.533 | 31.43 | 6962 | ok |
| repeated | 16 | openpyxl | normal | 10.244 | 34.20 | 6089 | ok |
| repeated | 16 | openpyxl | write_only | 16.965 | 34.38 | 6074 | ok |
| repeated | 16 | ruxcel | chunks | 2.143 | 31.52 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 2.481 | 31.34 | 7078 | ok |
| unique | 16 | openpyxl | normal | 12.098 | 34.39 | 6055 | ok |
| unique | 16 | openpyxl | write_only | 9.851 | 34.29 | 6039 | ok |
| unique | 16 | ruxcel | chunks | 1.837 | 31.55 | 7077 | ok |
| mixed | 16 | ruxcel | matrix | 3.028 | 31.55 | 7139 | ok |
| mixed | 16 | openpyxl | normal | 11.324 | 34.26 | 6443 | ok |
| mixed | 16 | openpyxl | write_only | 10.757 | 34.20 | 6427 | ok |
| mixed | 16 | ruxcel | chunks | 4.539 | 31.61 | 7139 | ok |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series pre001-check-openpyxl --check
python benchmarks/run.py --summary pre001-check-openpyxl
```
