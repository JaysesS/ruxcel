# W1 · pre001-pilot-xlsxwriter · pilot

Ruxcel 0.1.0 and xlsxwriter 3.3.7, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
The normal and constant_memory modes use temporary files during the timed write. The in_memory mode keeps temporary XML in RAM.

These runs do not contribute to the final statistics.

| Profile | Rows | Library | Mode | ms | Peak RSS, MiB | XLSX, bytes | Outcome |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 356.132 | 42.55 | 573404 | ok |
| numbers | 10000 | xlsxwriter | normal | 1337.095 | 58.84 | 578700 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 997.235 | 36.59 | 574640 | ok |
| numbers | 10000 | ruxcel | chunks | 393.360 | 42.91 | 573404 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 1119.103 | 75.20 | 578701 | ok |
| numbers | 100000 | ruxcel | matrix | 4328.981 | 146.74 | 5774662 | ok |
| numbers | 100000 | xlsxwriter | normal | 13904.405 | 346.58 | 5818123 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 14889.643 | 119.77 | 5774902 | ok |
| numbers | 100000 | ruxcel | chunks | 3535.797 | 147.42 | 5774662 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 10043.517 | 529.06 | 5818123 | ok |
| repeated | 10000 | ruxcel | matrix | 346.095 | 35.42 | 640209 | ok |
| repeated | 10000 | xlsxwriter | normal | 951.015 | 52.62 | 654215 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 1345.803 | 30.70 | 720230 | ok |
| repeated | 10000 | ruxcel | chunks | 366.044 | 35.56 | 640209 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 1031.717 | 70.54 | 654214 | ok |
| repeated | 100000 | ruxcel | matrix | 3564.832 | 71.66 | 6261470 | ok |
| repeated | 100000 | xlsxwriter | normal | 10997.924 | 285.70 | 6456593 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 18931.462 | 59.55 | 7153899 | ok |
| repeated | 100000 | ruxcel | chunks | 4936.053 | 72.66 | 6261471 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 12432.964 | 479.88 | 6456594 | ok |
| unique | 10000 | ruxcel | matrix | 389.567 | 50.14 | 675144 | ok |
| unique | 10000 | xlsxwriter | normal | 1881.470 | 78.15 | 1130056 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1751.481 | 42.73 | 677901 | ok |
| unique | 10000 | ruxcel | chunks | 323.465 | 50.22 | 675144 | ok |
| unique | 10000 | xlsxwriter | in_memory | 2219.011 | 98.54 | 1130055 | ok |
| unique | 100000 | ruxcel | matrix | 4052.817 | 223.79 | 6681006 | ok |
| unique | 100000 | xlsxwriter | normal | 50289.565 | 532.05 | 11247065 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 40105.405 | 181.70 | 6707846 | ok |
| unique | 100000 | ruxcel | chunks | 9129.060 | 227.20 | 6681006 | ok |
| unique | 100000 | xlsxwriter | in_memory | 19357.703 | 787.36 | 11247064 | ok |
| mixed | 10000 | ruxcel | matrix | 495.583 | 41.20 | 788041 | ok |
| mixed | 10000 | xlsxwriter | normal | 1890.536 | 58.57 | 873757 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 2110.936 | 34.80 | 793861 | ok |
| mixed | 10000 | ruxcel | chunks | 489.576 | 40.70 | 788041 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 1742.898 | 77.41 | 873756 | ok |
| mixed | 100000 | ruxcel | matrix | 4095.621 | 128.92 | 7739711 | ok |
| mixed | 100000 | xlsxwriter | normal | 14170.705 | 345.61 | 8671383 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 15852.432 | 97.16 | 7892403 | ok |
| mixed | 100000 | ruxcel | chunks | 4379.128 | 130.27 | 7739712 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 14842.778 | 547.60 | 8671383 | ok |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series pre001-pilot-xlsxwriter --pilot
python benchmarks/run.py --summary pre001-pilot-xlsxwriter
```
