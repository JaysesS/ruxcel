# O19 · pre001-10000-ruxcel

[Parameters](manifest.json) · [Processes](raw.jsonl)

Fixed modes outside the W1 ranking. Timing runs from workbook creation to XLSX bytes.
Median [min–max] of five processes after warmup. Memory in MiB before validation.
Growth is VmHWM minus VmRSS with the input ready in each process.

| Profile | Rows | Mode | ms | Initial RSS | Peak RSS | Growth | XLSX, bytes |
|---|---:|---|---:|---:|---:|---:|---:|
| numbers | 10000 | matrix | 317.049 [295.639–323.492] | 36.766 [36.695–36.980] | 43.102 [43.031–43.316] | 6.336 [6.332–6.336] | 573404.000 [573404.000–573404.000] |
| numbers | 10000 | chunks | 331.941 [298.123–395.602] | 36.777 [36.664–37.012] | 43.055 [42.918–43.406] | 6.266 [6.254–6.395] | 573404.000 [573404.000–573404.000] |
| repeated | 10000 | matrix | 376.981 [348.083–421.870] | 30.715 [30.676–30.828] | 35.293 [35.145–35.629] | 4.578 [4.438–4.852] | 640210.000 [640209.000–640210.000] |
| repeated | 10000 | chunks | 355.503 [350.452–408.863] | 30.699 [30.492–30.859] | 35.449 [35.223–35.484] | 4.730 [4.625–4.785] | 640209.000 [640209.000–640210.000] |
| unique | 10000 | matrix | 265.126 [244.600–330.898] | 42.902 [42.867–42.996] | 50.492 [50.227–50.594] | 7.496 [7.324–7.715] | 675145.000 [675145.000–675145.000] |
| unique | 10000 | chunks | 235.088 [232.758–245.316] | 42.867 [42.742–43.008] | 50.645 [50.324–50.863] | 7.652 [7.457–7.855] | 675145.000 [675145.000–675145.000] |
| mixed | 10000 | matrix | 291.037 [286.069–321.854] | 34.414 [34.227–34.535] | 41.168 [40.848–41.312] | 6.734 [6.621–6.875] | 788042.000 [788042.000–788042.000] |
| mixed | 10000 | chunks | 393.371 [325.264–443.223] | 34.441 [34.309–34.496] | 41.066 [40.875–41.305] | 6.570 [6.566–6.812] | 788042.000 [788042.000–788042.000] |

```bash
python benchmarks/results/o19/fixed.py --series pre001-10000-ruxcel --rows 10000 --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl
python benchmarks/results/o19/fixed.py --summary pre001-10000-ruxcel
```
