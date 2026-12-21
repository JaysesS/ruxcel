# Ruxcel 0.1.0 · pre001-i4-new

Sources `2000c63c993c`, Linux x86_64, CPython 3.14.0. [Environment](manifest.json) · [Processes](raw.jsonl).

Each scenario uses one warmup followed by five measurements in separate processes. Values show the median [min–max]. RSS includes setup and native allocations before validation. Statistics exclude incomplete series. Desktop Excel acceptance was deferred.

I4. Text in A1:A1000. Workbook creation or opening and input setup finish before timing. Total time includes writing and serialization to bytes. Write time ends just before to_bytes.

| Scenario | Profile | Mode | Input | Metadata | Batch size | Passed | Time, ms | First row, ms | Initial RSS, MiB | Peak RSS, MiB | XLSX, bytes | Write, ms |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| I4 | unique | scalar | new | — | — | 5/5 | 5.582 [5.065–6.168] | — | 29.008 [28.941–29.141] | 32.395 [32.137–32.473] | 15441.000 [15441.000–15441.000] | 1.737 [1.674–2.000] |
| I4 | unique | column | new | — | — | 5/5 | 4.383 [3.895–4.888] | — | 29.027 [29.004–29.156] | 32.453 [32.340–32.516] | 15440.000 [15440.000–15441.000] | 0.137 [0.114–0.347] |
| I4 | unique | matrix | new | — | — | 5/5 | 4.491 [4.109–5.321] | — | 29.109 [29.023–29.195] | 32.316 [32.262–32.535] | 15440.000 [15440.000–15440.000] | 0.253 [0.242–0.330] |

## Reproduction

Run from the repository root in an environment with the verified release wheel. Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case I4 --variant new --series pre001-i4-new --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --reference o20-complete-i4-new
python benchmarks/run.py --summary pre001-i4-new
```
