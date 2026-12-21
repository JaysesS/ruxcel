# W1 · pre001-pilot-openpyxl · pilot

Ruxcel 0.1.0 and openpyxl 3.1.5, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
Temporary files go in target/benchmark-cache. Write time includes temporary file I/O.

These runs do not contribute to the final statistics.

| Profile | Rows | Library | Mode | ms | Peak RSS, MiB | XLSX, bytes | Outcome |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 383.170 | 43.12 | 573403 | ok |
| numbers | 10000 | openpyxl | normal | 1533.055 | 103.13 | 601332 | ok |
| numbers | 10000 | openpyxl | write_only | 1244.149 | 43.66 | 601315 | ok |
| numbers | 10000 | ruxcel | chunks | 334.607 | 43.20 | 573404 | ok |
| numbers | 100000 | ruxcel | matrix | 3322.884 | 146.40 | 5774662 | ok |
| numbers | 100000 | openpyxl | normal | 15397.192 | 713.46 | 5970138 | ok |
| numbers | 100000 | openpyxl | write_only | 12346.201 | 126.48 | 5970115 | ok |
| numbers | 100000 | ruxcel | chunks | 3221.262 | 147.88 | 5774661 | ok |
| repeated | 10000 | ruxcel | matrix | 353.828 | 35.41 | 640209 | ok |
| repeated | 10000 | openpyxl | normal | 2225.604 | 96.96 | 720096 | ok |
| repeated | 10000 | openpyxl | write_only | 2060.672 | 37.57 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 380.220 | 35.41 | 640210 | ok |
| repeated | 100000 | ruxcel | matrix | 3963.759 | 71.61 | 6261471 | ok |
| repeated | 100000 | openpyxl | normal | 25474.561 | 651.82 | 7153767 | ok |
| repeated | 100000 | openpyxl | write_only | 20888.278 | 66.46 | 7153743 | ok |
| repeated | 100000 | ruxcel | chunks | 4685.090 | 72.24 | 6261470 | ok |
| unique | 10000 | ruxcel | matrix | 258.332 | 50.69 | 675144 | ok |
| unique | 10000 | openpyxl | normal | 2391.600 | 109.15 | 677772 | ok |
| unique | 10000 | openpyxl | write_only | 1884.374 | 49.83 | 677745 | ok |
| unique | 10000 | ruxcel | chunks | 311.165 | 50.52 | 675144 | ok |
| unique | 100000 | ruxcel | matrix | 3221.516 | 224.56 | 6681006 | ok |
| unique | 100000 | openpyxl | normal | 32307.127 | 774.41 | 6707714 | ok |
| unique | 100000 | openpyxl | write_only | 24028.641 | 188.63 | 6707686 | ok |
| unique | 100000 | ruxcel | chunks | 3930.185 | 227.30 | 6681006 | ok |
| mixed | 10000 | ruxcel | matrix | 412.341 | 40.98 | 788041 | ok |
| mixed | 10000 | openpyxl | normal | 2680.727 | 105.43 | 818336 | ok |
| mixed | 10000 | openpyxl | write_only | 2755.750 | 41.51 | 818313 | ok |
| mixed | 10000 | ruxcel | chunks | 383.159 | 40.89 | 788041 | ok |
| mixed | 100000 | ruxcel | matrix | 4167.482 | 128.88 | 7739711 | ok |
| mixed | 100000 | openpyxl | normal | 32139.701 | 737.86 | 8105687 | ok |
| mixed | 100000 | openpyxl | write_only | 30515.036 | 104.04 | 8105668 | ok |
| mixed | 100000 | ruxcel | chunks | 4088.594 | 129.91 | 7739712 | ok |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series pre001-pilot-openpyxl --pilot
python benchmarks/run.py --summary pre001-pilot-openpyxl
```
