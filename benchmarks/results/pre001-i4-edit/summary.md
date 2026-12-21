# Ruxcel 0.1.0 · pre001-i4-edit

Sources `2000c63c993c`, Linux x86_64, CPython 3.14.0. [Environment](manifest.json) · [Processes](raw.jsonl).

Each scenario uses one warmup followed by five measurements in separate processes. Values show the median [min–max]. RSS includes setup and native allocations before validation. Statistics exclude incomplete series. Desktop Excel acceptance was deferred.

I4. Text in A1:A1000. Workbook creation or opening and input setup finish before timing. Total time includes writing and serialization to bytes. Write time ends just before to_bytes.

| Scenario | Profile | Mode | Input | Metadata | Batch size | Passed | Time, ms | First row, ms | Initial RSS, MiB | Peak RSS, MiB | XLSX, bytes | Write, ms |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| I4 | unique | scalar | edit | — | — | 5/5 | 5.574 [4.864–5.606] | — | 30.898 [30.832–30.957] | 31.480 [31.359–31.559] | 13027.000 [13027.000–13027.000] | 2.085 [1.853–2.463] |
| I4 | unique | column | edit | — | — | 5/5 | 4.422 [3.903–5.998] | — | 30.973 [30.859–31.051] | 31.699 [31.586–31.777] | 13027.000 [13027.000–13027.000] | 0.143 [0.123–0.187] |
| I4 | unique | matrix | edit | — | — | 5/5 | 4.077 [3.416–5.004] | — | 31.031 [30.859–31.113] | 32.020 [31.852–32.102] | 13027.000 [13027.000–13027.000] | 0.400 [0.289–0.489] |

## Reproduction

Run from the repository root in an environment with the verified release wheel. Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case I4 --variant edit --series pre001-i4-edit --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --reference o20-complete-i4-edit
python benchmarks/run.py --summary pre001-i4-edit
```
