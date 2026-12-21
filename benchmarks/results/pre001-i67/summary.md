# Ruxcel 0.1.0 · pre001-i67

Sources `2000c63c993c`, Linux x86_64, CPython 3.14.0. [Environment](manifest.json) · [Processes](raw.jsonl).

Each scenario uses one warmup followed by five measurements in separate processes. Values show the median [min–max]. RSS includes setup and native allocations before validation. Statistics exclude incomplete series. Desktop Excel acceptance was deferred.

I6. Compare 24 individual inserts, each followed by commit, with one count=24 insert and commit. Peak memory includes setup. Checksums were verified before and after the XLSX round trip.

I7. Timing covers Template.render. Peak memory resets after compilation. Checks cover 32 slots, style, the untouched sheet, the source template and reopening the XLSX.

| Scenario | Profile | Mode | Input | Metadata | Batch size | Passed | Time, ms | First row, ms | Initial RSS, MiB | Peak RSS, MiB | XLSX, bytes |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| I6 | plain | single | 0 cells | — | — | 5/5 | 0.141 [0.093–0.164] | — | 29.629 [29.480–29.699] | 29.629 [29.480–29.699] | 5655.000 [5655.000–5655.000] |
| I6 | plain | batch | 0 cells | — | — | 5/5 | 0.039 [0.028–0.043] | — | 29.727 [29.609–29.738] | 29.727 [29.609–29.738] | 5655.000 [5655.000–5655.000] |
| I6 | rich | single | 0 cells | — | — | 5/5 | 0.111 [0.096–0.185] | — | 29.656 [29.500–29.785] | 29.656 [29.500–29.785] | 5655.000 [5655.000–5655.000] |
| I6 | rich | batch | 0 cells | — | — | 5/5 | 0.029 [0.027–0.042] | — | 29.625 [29.598–29.750] | 29.625 [29.598–29.750] | 5655.000 [5655.000–5655.000] |
| I6 | plain | single | 2000 cells | — | — | 5/5 | 0.107 [0.102–0.172] | — | 29.832 [29.758–29.863] | 29.832 [29.758–29.863] | 20879.000 [20879.000–20879.000] |
| I6 | plain | batch | 2000 cells | — | — | 5/5 | 0.035 [0.027–0.089] | — | 29.773 [29.660–29.934] | 29.773 [29.660–29.934] | 20879.000 [20879.000–20879.000] |
| I6 | rich | single | 2000 cells | — | — | 5/5 | 0.754 [0.739–0.931] | — | 31.520 [31.312–31.637] | 32.004 [31.656–32.281] | 21364.000 [21364.000–21364.000] |
| I6 | rich | batch | 2000 cells | — | — | 5/5 | 0.090 [0.073–0.166] | — | 31.457 [31.375–31.629] | 32.004 [31.820–32.105] | 21364.000 [21364.000–21364.000] |
| I6 | plain | single | 8000 cells | — | — | 5/5 | 0.147 [0.116–0.190] | — | 30.445 [30.324–30.605] | 30.445 [30.324–30.605] | 64715.000 [64714.000–64715.000] |
| I6 | plain | batch | 8000 cells | — | — | 5/5 | 0.037 [0.027–0.054] | — | 30.473 [30.359–30.547] | 30.473 [30.359–30.547] | 64714.000 [64714.000–64715.000] |
| I6 | rich | single | 8000 cells | — | — | 5/5 | 4.065 [3.683–5.357] | — | 37.508 [37.473–37.578] | 40.102 [39.785–40.242] | 67032.000 [67032.000–67032.000] |
| I6 | rich | batch | 8000 cells | — | — | 5/5 | 0.413 [0.306–0.572] | — | 37.512 [37.426–37.629] | 40.199 [39.812–40.219] | 67031.000 [67031.000–67031.000] |
| I7 | 1 blocks | render | 0 cells | — | — | 5/5 | 0.205 [0.174–0.622] | — | 28.492 [28.469–28.621] | 30.020 [29.996–30.148] | 6963.000 [6963.000–6963.000] |
| I7 | 8 blocks | render | 0 cells | — | — | 5/5 | 0.609 [0.576–0.689] | — | 28.391 [28.355–28.461] | 29.965 [29.930–30.055] | 6910.000 [6910.000–6911.000] |
| I7 | 32 blocks | render | 0 cells | — | — | 5/5 | 2.058 [1.915–4.062] | — | 28.441 [28.254–28.484] | 29.984 [29.816–30.027] | 6589.000 [6589.000–6589.000] |
| I7 | 1 blocks | render | 2000 cells | — | — | 5/5 | 0.196 [0.186–0.229] | — | 28.574 [28.457–28.637] | 30.102 [29.984–30.164] | 21869.000 [21869.000–21869.000] |
| I7 | 8 blocks | render | 2000 cells | — | — | 5/5 | 0.665 [0.565–0.694] | — | 28.605 [28.484–28.695] | 30.184 [30.059–30.270] | 22131.000 [22131.000–22131.000] |
| I7 | 32 blocks | render | 2000 cells | — | — | 5/5 | 1.998 [1.848–2.063] | — | 28.512 [28.391–28.625] | 30.086 [29.965–30.203] | 21933.000 [21933.000–21933.000] |
| I7 | 1 blocks | render | 8000 cells | — | — | 5/5 | 0.217 [0.204–0.266] | — | 29.156 [29.133–29.246] | 30.715 [30.691–30.805] | 66240.000 [66240.000–66240.000] |
| I7 | 8 blocks | render | 8000 cells | — | — | 5/5 | 0.775 [0.647–1.337] | — | 29.270 [29.145–29.371] | 30.855 [30.730–30.957] | 66502.000 [66502.000–66502.000] |
| I7 | 32 blocks | render | 8000 cells | — | — | 5/5 | 2.049 [1.775–2.265] | — | 29.234 [29.164–29.305] | 30.824 [30.754–30.875] | 66304.000 [66304.000–66304.000] |
| I7 | 1 blocks | render | 50000 cells | — | — | 5/5 | 0.290 [0.278–0.297] | — | 31.324 [31.223–31.371] | 32.957 [32.852–33.004] | 376585.000 [376584.000–376585.000] |
| I7 | 8 blocks | render | 50000 cells | — | — | 5/5 | 0.751 [0.717–0.770] | — | 31.164 [31.043–31.250] | 32.797 [32.676–32.879] | 376846.000 [376846.000–376847.000] |
| I7 | 32 blocks | render | 50000 cells | — | — | 5/5 | 2.335 [2.165–2.548] | — | 31.164 [31.156–31.273] | 32.812 [32.793–32.930] | 376649.000 [376648.000–376649.000] |

## Reproduction

Run from the repository root in an environment with the verified release wheel. Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case I6 I7 --series pre001-i67 --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --reference o20-complete-i67
python benchmarks/run.py --summary pre001-i67
```
