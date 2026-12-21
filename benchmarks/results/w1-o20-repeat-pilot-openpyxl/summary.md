# W1 · w1-o20-repeat-pilot-openpyxl · pilot

Ruxcel 0.1.0 and openpyxl 3.1.5, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
Temporary files go in target/benchmark-cache. Write time includes temporary file I/O.

These runs do not contribute to the final statistics.

| Profile | Rows | Library | Mode | ms | Peak RSS, MiB | XLSX, bytes | Outcome |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 328.750 | 42.70 | 573402 | ok |
| numbers | 10000 | openpyxl | normal | 1421.665 | 103.34 | 601335 | ok |
| numbers | 10000 | openpyxl | write_only | 1202.784 | 43.57 | 601315 | ok |
| numbers | 10000 | ruxcel | chunks | 346.041 | 42.77 | 573404 | ok |
| numbers | 100000 | ruxcel | matrix | 3392.400 | 146.22 | 5774661 | ok |
| numbers | 100000 | openpyxl | normal | 16088.785 | 713.63 | 5970137 | ok |
| numbers | 100000 | openpyxl | write_only | 11718.620 | 126.82 | 5970117 | ok |
| numbers | 100000 | ruxcel | chunks | 3151.013 | 147.89 | 5774661 | ok |
| repeated | 10000 | ruxcel | matrix | 358.899 | 35.02 | 640209 | ok |
| repeated | 10000 | openpyxl | normal | 1897.813 | 97.16 | 720096 | ok |
| repeated | 10000 | openpyxl | write_only | 1750.702 | 37.73 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 356.514 | 35.29 | 640209 | ok |
| repeated | 100000 | ruxcel | matrix | 3616.766 | 71.61 | 6261470 | ok |
| repeated | 100000 | openpyxl | normal | 20745.192 | 652.31 | 7153767 | ok |
| repeated | 100000 | openpyxl | write_only | 17232.986 | 66.38 | 7153742 | ok |
| repeated | 100000 | ruxcel | chunks | 3283.545 | 72.41 | 6261471 | ok |
| unique | 10000 | ruxcel | matrix | 236.131 | 50.49 | 675144 | ok |
| unique | 10000 | openpyxl | normal | 1876.458 | 109.43 | 677772 | ok |
| unique | 10000 | openpyxl | write_only | 1687.796 | 50.09 | 677745 | ok |
| unique | 10000 | ruxcel | chunks | 240.271 | 50.65 | 675145 | ok |
| unique | 100000 | ruxcel | matrix | 2511.366 | 224.39 | 6681006 | ok |
| unique | 100000 | openpyxl | normal | 21827.533 | 774.79 | 6707714 | ok |
| unique | 100000 | openpyxl | write_only | 18198.249 | 188.65 | 6707687 | ok |
| unique | 100000 | ruxcel | chunks | 2731.589 | 227.20 | 6681007 | ok |
| mixed | 10000 | ruxcel | matrix | 294.966 | 41.07 | 788042 | ok |
| mixed | 10000 | openpyxl | normal | 1938.460 | 105.90 | 818335 | ok |
| mixed | 10000 | openpyxl | write_only | 1955.236 | 41.52 | 818313 | ok |
| mixed | 10000 | ruxcel | chunks | 296.710 | 40.76 | 788042 | ok |
| mixed | 100000 | ruxcel | matrix | 3281.457 | 128.88 | 7739712 | ok |
| mixed | 100000 | openpyxl | normal | 21778.438 | 738.10 | 8105686 | ok |
| mixed | 100000 | openpyxl | write_only | 20199.001 | 104.09 | 8105667 | ok |
| mixed | 100000 | ruxcel | chunks | 3305.830 | 129.71 | 7739712 | ok |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-repeat-pilot-openpyxl --pilot
python benchmarks/run.py --summary w1-o20-repeat-pilot-openpyxl
```
