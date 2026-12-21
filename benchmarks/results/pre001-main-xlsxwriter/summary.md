# W1 · pre001-main-xlsxwriter · main

Ruxcel 0.1.0 and xlsxwriter 3.3.7, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
The normal and constant_memory modes use temporary files during the timed write. The in_memory mode keeps temporary XML in RAM.

[Pilot runs](../pre001-pilot-xlsxwriter/summary.md). One warmup and five measurements per library.
Values show the median [min–max]. The last column divides the other library's time by Ruxcel's time.
Ratios require fully validated pairs with alternating execution order.

| Profile | Rows | Ruxcel | ms | MiB | XLSX, bytes | xlsxwriter | ms | MiB | XLSX, bytes | Ratio |
|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|
| numbers | 10000 | matrix | 312.39 [307.82–334.14] | 42.96 [42.66–43.13] | 573404.00 [573404.00–573404.00] | constant_memory | 881.78 [865.46–944.78] | 36.69 [36.51–36.81] | 574640.00 [574640.00–574640.00] | 2.823× |
| numbers | 100000 | chunks | 3005.40 [2930.52–3144.17] | 147.65 [147.41–147.83] | 5774661.00 [5774661.00–5774662.00] | in_memory | 8714.24 [8612.03–9165.11] | 528.74 [528.54–528.84] | 5818122.00 [5818122.00–5818123.00] | 2.900× |
| repeated | 10000 | matrix | 324.49 [312.00–348.59] | 35.54 [35.39–35.57] | 640210.00 [640209.00–640210.00] | normal | 890.99 [838.59–927.78] | 52.66 [52.64–52.81] | 654215.00 [654215.00–654215.00] | 2.746× |
| repeated | 100000 | matrix | 3323.49 [3141.45–3440.69] | 71.82 [71.73–71.98] | 6261470.00 [6261470.00–6261471.00] | normal | 9025.31 [8651.00–9327.85] | 285.70 [285.58–285.89] | 6456594.00 [6456593.00–6456594.00] | 2.716× |
| unique | 10000 | chunks | 231.74 [227.42–254.46] | 50.82 [50.60–50.94] | 675144.00 [675144.00–675145.00] | constant_memory | 1105.16 [1070.23–1198.76] | 42.79 [42.72–42.89] | 677901.00 [677900.00–677901.00] | 4.769× |
| unique | 100000 | matrix | 2472.31 [2422.61–2799.05] | 224.62 [224.46–224.68] | 6681006.00 [6681006.00–6681007.00] | in_memory | 13376.05 [13092.35–14158.42] | 787.51 [787.25–787.73] | 11247065.00 [11247064.00–11247066.00] | 5.410× |
| mixed | 10000 | chunks | 316.13 [285.60–346.30] | 41.12 [41.07–41.24] | 788041.00 [788041.00–788042.00] | in_memory | 1068.37 [1008.35–1225.81] | 77.80 [77.68–77.96] | 873756.00 [873756.00–873757.00] | 3.380× |
| mixed | 100000 | matrix | 2879.27 [2843.22–3114.75] | 129.07 [128.93–129.19] | 7739711.00 [7739711.00–7739712.00] | normal | 10682.15 [10522.72–11616.15] | 345.44 [345.35–345.64] | 8671383.00 [8671383.00–8671383.00] | 3.710× |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series pre001-main-xlsxwriter --from-pilot pre001-pilot-xlsxwriter
python benchmarks/run.py --summary pre001-main-xlsxwriter
```
