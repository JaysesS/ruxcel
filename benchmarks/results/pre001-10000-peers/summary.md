# O19 · pre001-10000-peers

[Parameters](manifest.json) · [Processes](raw.jsonl)

Fixed modes outside the W1 ranking. Timing runs from workbook creation to XLSX bytes.
Median [min–max] of five processes after warmup. Memory in MiB before validation.
Growth is VmHWM minus VmRSS with the input ready in each process.

| Profile | Rows | Mode | ms | Initial RSS | Peak RSS | Growth | XLSX, bytes |
|---|---:|---|---:|---:|---:|---:|---:|
| numbers | 10000 | write_only | 1419.730 [1284.044–1464.798] | 42.242 [42.156–42.289] | 43.520 [43.391–43.602] | 1.234 [1.230–1.359] | 601315.000 [601314.000–601316.000] |
| numbers | 10000 | constant_memory | 1084.112 [979.844–1190.750] | 35.555 [35.500–35.586] | 36.672 [36.617–36.699] | 1.117 [1.113–1.145] | 574640.000 [574639.000–574640.000] |
| repeated | 10000 | write_only | 1993.586 [1731.327–2138.095] | 36.125 [35.984–36.172] | 37.570 [37.477–37.613] | 1.449 [1.441–1.492] | 720073.000 [720073.000–720074.000] |
| repeated | 10000 | constant_memory | 1436.412 [1407.616–1711.937] | 29.484 [29.352–29.574] | 30.723 [30.590–30.812] | 1.238 [1.238–1.238] | 720230.000 [720230.000–720231.000] |
| unique | 10000 | write_only | 1966.337 [1719.556–2188.439] | 48.387 [48.199–48.465] | 49.867 [49.680–50.043] | 1.480 [1.480–1.578] | 677746.000 [677745.000–677746.000] |
| unique | 10000 | constant_memory | 1199.862 [1141.632–1390.394] | 41.664 [41.605–41.879] | 42.863 [42.805–43.078] | 1.199 [1.195–1.199] | 677901.000 [677900.000–677901.000] |
| mixed | 10000 | write_only | 2404.771 [2289.278–2664.257] | 39.805 [39.746–39.973] | 41.473 [41.410–41.641] | 1.668 [1.664–1.668] | 818312.000 [818312.000–818313.000] |
| mixed | 10000 | constant_memory | 1361.119 [1314.760–1534.454] | 33.277 [33.152–33.281] | 34.832 [34.703–34.836] | 1.555 [1.551–1.555] | 793860.000 [793860.000–793861.000] |

```bash
python benchmarks/results/o19/fixed.py --series pre001-10000-peers --rows 10000 --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --competitors
python benchmarks/results/o19/fixed.py --summary pre001-10000-peers
```
