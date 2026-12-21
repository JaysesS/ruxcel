# W1 · pre001-check-xlsxwriter · check

Ruxcel 0.1.0 and xlsxwriter 3.3.7, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
The normal and constant_memory modes use temporary files during the timed write. The in_memory mode keeps temporary XML in RAM.

These runs do not contribute to the final statistics.

| Profile | Rows | Library | Mode | ms | Peak RSS, MiB | XLSX, bytes | Outcome |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 2.050 | 31.30 | 6030 | ok |
| numbers | 16 | xlsxwriter | normal | 9.102 | 27.16 | 6038 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 8.974 | 27.08 | 6021 | ok |
| numbers | 16 | ruxcel | chunks | 2.009 | 31.37 | 6030 | ok |
| numbers | 16 | xlsxwriter | in_memory | 5.229 | 27.07 | 6037 | ok |
| repeated | 16 | ruxcel | matrix | 1.746 | 31.38 | 6961 | ok |
| repeated | 16 | xlsxwriter | normal | 9.602 | 27.23 | 6970 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 9.511 | 27.21 | 6220 | ok |
| repeated | 16 | ruxcel | chunks | 1.615 | 31.26 | 6961 | ok |
| repeated | 16 | xlsxwriter | in_memory | 6.654 | 27.15 | 6971 | ok |
| unique | 16 | ruxcel | matrix | 1.601 | 31.35 | 7077 | ok |
| unique | 16 | xlsxwriter | normal | 8.039 | 27.24 | 7085 | ok |
| unique | 16 | xlsxwriter | constant_memory | 7.593 | 27.10 | 6187 | ok |
| unique | 16 | ruxcel | chunks | 2.326 | 31.38 | 7077 | ok |
| unique | 16 | xlsxwriter | in_memory | 4.713 | 27.33 | 7084 | ok |
| mixed | 16 | ruxcel | matrix | 3.221 | 31.62 | 7139 | ok |
| mixed | 16 | xlsxwriter | normal | 10.803 | 27.11 | 7120 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 7.870 | 27.30 | 6580 | ok |
| mixed | 16 | ruxcel | chunks | 2.874 | 31.59 | 7139 | ok |
| mixed | 16 | xlsxwriter | in_memory | 7.149 | 27.14 | 7121 | ok |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series pre001-check-xlsxwriter --check
python benchmarks/run.py --summary pre001-check-xlsxwriter
```
