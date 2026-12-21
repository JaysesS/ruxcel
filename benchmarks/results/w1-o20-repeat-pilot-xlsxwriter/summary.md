# W1 · w1-o20-repeat-pilot-xlsxwriter · pilot

Ruxcel 0.1.0 and xlsxwriter 3.3.7, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
The normal and constant_memory modes use temporary files during the timed write. The in_memory mode keeps temporary XML in RAM.

These runs do not contribute to the final statistics.

| Profile | Rows | Library | Mode | ms | Peak RSS, MiB | XLSX, bytes | Outcome |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 319.933 | 42.52 | 573403 | ok |
| numbers | 10000 | xlsxwriter | normal | 995.775 | 58.74 | 578701 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 995.630 | 36.68 | 574639 | ok |
| numbers | 10000 | ruxcel | chunks | 339.759 | 42.84 | 573403 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 871.932 | 75.25 | 578701 | ok |
| numbers | 100000 | ruxcel | matrix | 3018.959 | 146.51 | 5774661 | ok |
| numbers | 100000 | xlsxwriter | normal | 9460.135 | 346.39 | 5818122 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 9456.147 | 119.46 | 5774902 | ok |
| numbers | 100000 | ruxcel | chunks | 3175.051 | 147.36 | 5774662 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 9312.387 | 528.96 | 5818123 | ok |
| repeated | 10000 | ruxcel | matrix | 328.320 | 34.98 | 640210 | ok |
| repeated | 10000 | xlsxwriter | normal | 886.193 | 52.63 | 654214 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 1138.184 | 30.60 | 720230 | ok |
| repeated | 10000 | ruxcel | chunks | 339.164 | 35.21 | 640210 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 859.235 | 71.11 | 654214 | ok |
| repeated | 100000 | ruxcel | matrix | 3281.726 | 71.52 | 6261470 | ok |
| repeated | 100000 | xlsxwriter | normal | 10056.434 | 285.79 | 6456593 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 12324.395 | 59.58 | 7153898 | ok |
| repeated | 100000 | ruxcel | chunks | 3769.466 | 72.34 | 6261470 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 9510.482 | 480.39 | 6456593 | ok |
| unique | 10000 | ruxcel | matrix | 237.668 | 50.34 | 675145 | ok |
| unique | 10000 | xlsxwriter | normal | 1392.474 | 78.28 | 1130056 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1199.570 | 42.98 | 677900 | ok |
| unique | 10000 | ruxcel | chunks | 266.349 | 50.66 | 675144 | ok |
| unique | 10000 | xlsxwriter | in_memory | 1438.845 | 99.25 | 1130056 | ok |
| unique | 100000 | ruxcel | matrix | 2480.283 | 224.38 | 6681005 | ok |
| unique | 100000 | xlsxwriter | normal | 15534.191 | 531.93 | 11247065 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 11535.034 | 181.68 | 6707846 | ok |
| unique | 100000 | ruxcel | chunks | 2792.862 | 227.30 | 6681007 | ok |
| unique | 100000 | xlsxwriter | in_memory | 15100.315 | 787.49 | 11247066 | ok |
| mixed | 10000 | ruxcel | matrix | 307.027 | 41.19 | 788041 | ok |
| mixed | 10000 | xlsxwriter | normal | 1284.835 | 58.80 | 873757 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 1518.994 | 34.92 | 793861 | ok |
| mixed | 10000 | ruxcel | chunks | 388.652 | 40.87 | 788041 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 1278.892 | 77.82 | 873757 | ok |
| mixed | 100000 | ruxcel | matrix | 3434.891 | 128.77 | 7739711 | ok |
| mixed | 100000 | xlsxwriter | normal | 11828.850 | 345.63 | 8671383 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 12212.300 | 97.11 | 7892404 | ok |
| mixed | 100000 | ruxcel | chunks | 3333.554 | 129.53 | 7739711 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 11844.473 | 547.70 | 8671383 | ok |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-repeat-pilot-xlsxwriter --pilot
python benchmarks/run.py --summary w1-o20-repeat-pilot-xlsxwriter
```
