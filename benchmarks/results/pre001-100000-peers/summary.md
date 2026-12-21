# O19 · pre001-100000-peers

[Parameters](manifest.json) · [Processes](raw.jsonl)

Fixed modes outside the W1 ranking. Timing runs from workbook creation to XLSX bytes.
Median [min–max] of five processes after warmup. Memory in MiB before validation.
Growth is VmHWM minus VmRSS with the input ready in each process.

| Profile | Rows | Mode | ms | Initial RSS | Peak RSS | Growth | XLSX, bytes |
|---|---:|---|---:|---:|---:|---:|---:|
| numbers | 100000 | write_only | 13824.960 [13502.277–14021.164] | 120.438 [120.355–120.473] | 126.594 [126.496–126.617] | 6.148 [6.141–6.188] | 5970117.000 [5970116.000–5970118.000] |
| numbers | 100000 | constant_memory | 10155.324 [9864.597–10712.310] | 113.668 [113.582–113.805] | 119.426 [119.340–119.562] | 5.758 [5.754–5.758] | 5774902.000 [5774901.000–5774903.000] |
| repeated | 100000 | write_only | 18458.096 [17826.519–19160.524] | 58.996 [58.840–59.020] | 66.473 [66.316–66.496] | 7.477 [7.473–7.477] | 7153743.000 [7153742.000–7153745.000] |
| repeated | 100000 | constant_memory | 10724.142 [10594.735–11497.584] | 52.543 [52.453–52.594] | 59.598 [59.508–59.652] | 7.055 [7.055–7.059] | 7153899.000 [7153898.000–7153900.000] |
| unique | 100000 | write_only | 16326.712 [15882.454–18520.613] | 181.715 [181.664–181.781] | 188.590 [188.492–188.609] | 6.828 [6.828–6.887] | 6707685.000 [6707685.000–6707686.000] |
| unique | 100000 | constant_memory | 12534.919 [11833.309–12783.050] | 175.008 [174.848–175.109] | 181.672 [181.512–181.773] | 6.664 [6.660–6.664] | 6707846.000 [6707846.000–6707846.000] |
| mixed | 100000 | write_only | 20017.069 [19664.295–20660.074] | 96.066 [95.957–96.098] | 104.207 [104.129–104.234] | 8.117 [8.117–8.277] | 8105666.000 [8105666.000–8105669.000] |
| mixed | 100000 | constant_memory | 11464.402 [11381.542–11745.114] | 89.129 [89.039–89.199] | 97.102 [97.012–97.172] | 7.973 [7.973–7.973] | 7892403.000 [7892402.000–7892403.000] |

```bash
python benchmarks/results/o19/fixed.py --series pre001-100000-peers --rows 100000 --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --competitors
python benchmarks/results/o19/fixed.py --summary pre001-100000-peers
```
