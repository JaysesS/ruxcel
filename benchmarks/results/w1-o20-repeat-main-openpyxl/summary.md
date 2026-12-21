# W1 · w1-o20-repeat-main-openpyxl · main

Ruxcel 0.1.0 and openpyxl 3.1.5, CPython 3.14.0.
[Environment, modes and hashes](manifest.json) · [Raw data](raw.jsonl).

Timing covers workbook creation through final XLSX bytes. Imports, matrix preparation and validation are excluded.
Peak RSS includes input loading and native process memory before validation.
Temporary files go in target/benchmark-cache. Write time includes temporary file I/O.

[Pilot runs](../w1-o20-repeat-pilot-openpyxl/summary.md). One warmup and five measurements per library.
Values show the median [min–max]. The last column divides the other library's time by Ruxcel's time.
Ratios require fully validated pairs with alternating execution order.

| Profile | Rows | Ruxcel | ms | MiB | XLSX, bytes | openpyxl | ms | MiB | XLSX, bytes | Ratio |
|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|
| numbers | 10000 | matrix | 316.41 [313.32–355.31] | 42.84 [42.68–42.94] | 573404.00 [573404.00–573404.00] | write_only | 1218.27 [1111.10–1330.71] | 43.51 [43.42–43.65] | 601315.00 [601314.00–601315.00] | 3.850× |
| numbers | 100000 | chunks | 3081.32 [2975.97–3137.89] | 147.38 [147.04–147.57] | 5774661.00 [5774660.00–5774662.00] | write_only | 12189.72 [11515.35–12408.78] | 126.62 [126.50–126.73] | 5970116.00 [5970115.00–5970116.00] | 3.956× |
| repeated | 10000 | chunks | 362.80 [328.15–370.50] | 35.23 [35.20–35.46] | 640209.00 [640208.00–640209.00] | write_only | 1743.13 [1626.99–1942.47] | 37.70 [37.52–37.88] | 720074.00 [720072.00–720074.00] | 4.805× |
| repeated | 100000 | chunks | 3503.72 [3407.05–3668.53] | 72.40 [72.35–72.46] | 6261470.00 [6261469.00–6261471.00] | write_only | 16911.04 [16383.49–18091.06] | 66.53 [66.42–66.71] | 7153744.00 [7153742.00–7153744.00] | 4.827× |
| unique | 10000 | matrix | 225.98 [224.98–239.40] | 50.35 [50.27–50.52] | 675144.00 [675143.00–675145.00] | write_only | 1521.88 [1492.99–1545.92] | 50.04 [49.80–50.11] | 677746.00 [677745.00–677746.00] | 6.734× |
| unique | 100000 | matrix | 2263.38 [2251.05–2318.08] | 223.42 [223.36–223.46] | 6681006.00 [6681005.00–6681007.00] | write_only | 15008.00 [14660.41–16941.55] | 188.48 [188.43–188.89] | 6707685.00 [6707684.00–6707686.00] | 6.631× |
| mixed | 10000 | matrix | 276.48 [273.67–297.81] | 41.07 [40.80–41.09] | 788041.00 [788040.00–788041.00] | normal | 1764.11 [1705.45–1889.89] | 105.80 [105.72–106.02] | 818335.00 [818332.00–818337.00] | 6.380× |
| mixed | 100000 | matrix | 2983.15 [2908.08–3177.20] | 128.78 [128.65–128.84] | 7739712.00 [7739711.00–7739712.00] | write_only | 20017.27 [19479.12–21257.60] | 104.23 [104.09–104.37] | 8105666.00 [8105666.00–8105668.00] | 6.710× |

Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-repeat-main-openpyxl --from-pilot w1-o20-repeat-pilot-openpyxl
python benchmarks/run.py --summary w1-o20-repeat-main-openpyxl
```
