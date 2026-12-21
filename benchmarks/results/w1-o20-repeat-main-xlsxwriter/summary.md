# W1 · w1-o20-repeat-main-xlsxwriter · main

Ruxcel 0.1.0 and xlsxwriter 3.3.7, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
The normal and constant_memory modes use temporary files during the timed write. The in_memory mode keeps temporary XML in RAM.

[Pilot runs](../w1-o20-repeat-pilot-xlsxwriter/summary.md). One warmup and five measurements per library.
Values show the median [min–max]. The last column divides the other library's time by Ruxcel's time.
Ratios require fully validated pairs with alternating execution order.

| Profile | Rows | Ruxcel | ms | MiB | XLSX, bytes | xlsxwriter | ms | MiB | XLSX, bytes | Ratio |
|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|
| numbers | 10000 | matrix | 310.69 [308.55–324.77] | 42.70 [42.60–42.79] | 573403.00 [573403.00–573404.00] | in_memory | 899.11 [882.22–958.86] | 75.29 [75.21–75.36] | 578700.00 [578700.00–578701.00] | 2.894× |
| numbers | 100000 | matrix | 3072.48 [3009.96–3202.46] | 146.48 [146.41–146.61] | 5774661.00 [5774660.00–5774661.00] | in_memory | 9499.95 [9366.61–9833.34] | 529.00 [528.79–529.20] | 5818122.00 [5818122.00–5818122.00] | 3.092× |
| repeated | 10000 | matrix | 355.30 [325.52–368.40] | 35.20 [34.98–35.36] | 640209.00 [640208.00–640209.00] | in_memory | 956.45 [890.90–987.98] | 71.00 [70.96–71.11] | 654214.00 [654213.00–654214.00] | 2.692× |
| repeated | 100000 | matrix | 3363.94 [3260.46–3571.22] | 71.57 [71.44–71.69] | 6261469.00 [6261469.00–6261470.00] | in_memory | 9847.94 [9139.33–10656.47] | 480.29 [480.13–480.40] | 6456594.00 [6456593.00–6456594.00] | 2.928× |
| unique | 10000 | matrix | 231.83 [227.13–256.35] | 50.55 [50.46–50.58] | 675144.00 [675143.00–675145.00] | constant_memory | 1109.82 [1080.26–1395.60] | 42.95 [42.80–43.04] | 677901.00 [677900.00–677901.00] | 4.787× |
| unique | 100000 | matrix | 2356.48 [2283.39–2602.26] | 224.32 [224.31–224.54] | 6681006.00 [6681006.00–6681006.00] | constant_memory | 10703.91 [10475.52–11329.01] | 181.66 [181.53–181.75] | 6707845.00 [6707845.00–6707845.00] | 4.542× |
| mixed | 10000 | matrix | 281.43 [279.56–300.87] | 41.00 [40.89–41.14] | 788041.00 [788040.00–788042.00] | in_memory | 1004.47 [995.43–1107.73] | 77.79 [77.71–78.04] | 873756.00 [873756.00–873757.00] | 3.569× |
| mixed | 100000 | chunks | 3201.13 [2828.22–3272.63] | 129.96 [129.91–130.00] | 7739710.00 [7739710.00–7739711.00] | normal | 11436.84 [10368.60–11949.32] | 345.62 [345.25–345.75] | 8671382.00 [8671382.00–8671383.00] | 3.573× |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-repeat-main-xlsxwriter --from-pilot w1-o20-repeat-pilot-xlsxwriter
python benchmarks/run.py --summary w1-o20-repeat-main-xlsxwriter
```
