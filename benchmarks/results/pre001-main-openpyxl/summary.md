# W1 · pre001-main-openpyxl · main

Ruxcel 0.1.0 and openpyxl 3.1.5, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
Temporary files go in target/benchmark-cache. Write time includes temporary file I/O.

[Pilot runs](../pre001-pilot-openpyxl/summary.md). One warmup and five measurements per library.
Values show the median [min–max]. The last column divides the other library's time by Ruxcel's time.
Ratios require fully validated pairs with alternating execution order.

| Profile | Rows | Ruxcel | ms | MiB | XLSX, bytes | openpyxl | ms | MiB | XLSX, bytes | Ratio |
|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|
| numbers | 10000 | chunks | 402.43 [362.40–457.91] | 42.87 [42.68–43.01] | 573403.00 [573403.00–573404.00] | write_only | 1583.54 [1497.32–1952.70] | 43.42 [43.28–43.43] | 601314.00 [601314.00–601315.00] | 3.935× |
| numbers | 100000 | chunks | 4022.08 [3379.59–4361.70] | 147.57 [147.22–147.83] | 5774661.00 [5774661.00–5774662.00] | write_only | 14498.06 [13508.20–15332.85] | 126.54 [126.46–126.63] | 5970117.00 [5970116.00–5970117.00] | 3.605× |
| repeated | 10000 | matrix | 405.01 [361.23–453.04] | 35.43 [35.32–35.57] | 640209.00 [640209.00–640210.00] | write_only | 2079.41 [2029.10–2284.14] | 37.55 [37.36–37.64] | 720074.00 [720073.00–720074.00] | 5.134× |
| repeated | 100000 | matrix | 4120.69 [3482.18–4237.44] | 71.79 [71.77–71.93] | 6261470.00 [6261470.00–6261471.00] | write_only | 20819.73 [18507.54–22740.55] | 66.47 [66.41–66.49] | 7153743.00 [7153743.00–7153744.00] | 5.052× |
| unique | 10000 | matrix | 260.89 [257.65–284.86] | 50.73 [50.71–50.82] | 675145.00 [675145.00–675145.00] | write_only | 1980.79 [1871.96–2045.50] | 49.89 [49.69–49.97] | 677746.00 [677745.00–677746.00] | 7.592× |
| unique | 100000 | matrix | 3216.28 [2791.85–3268.48] | 224.66 [224.58–224.72] | 6681007.00 [6681006.00–6681007.00] | write_only | 20258.66 [19361.82–21890.99] | 188.55 [188.46–188.61] | 6707686.00 [6707685.00–6707687.00] | 6.299× |
| mixed | 10000 | chunks | 376.79 [318.20–413.63] | 41.10 [40.77–41.24] | 788042.00 [788041.00–788042.00] | normal | 2480.07 [2350.72–2727.17] | 105.54 [105.00–105.71] | 818335.00 [818333.00–818337.00] | 6.582× |
| mixed | 100000 | chunks | 3124.81 [2970.34–3329.57] | 130.08 [129.81–130.15] | 7739711.00 [7739711.00–7739712.00] | write_only | 19841.06 [19496.36–21302.55] | 104.31 [104.20–104.38] | 8105666.00 [8105666.00–8105670.00] | 6.350× |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series pre001-main-openpyxl --from-pilot pre001-pilot-openpyxl
python benchmarks/run.py --summary pre001-main-openpyxl
```
