# Ruxcel 0.1.0 · pre001-i5-normal

Sources `2000c63c993c`, Linux x86_64, CPython 3.14.0. [Environment](manifest.json) · [Processes](raw.jsonl).

Each scenario uses one warmup followed by five measurements in separate processes. Values show the median [min–max]. RSS includes setup and native allocations before validation. Statistics exclude incomplete series. Desktop Excel acceptance was deferred.

I5. The benchmark times opening and saving a workbook with three sheets, Data1–Data3, to a new file. For save_edit, only Data2!A3 changes before timing. Hashing the source with SHA-256 warms the file cache. All decompressed parts were checked against the reference. Warmup saves were also reopened.

| Scenario | Profile | Mode | Input | Metadata | Batch size | Passed | Time, ms | First row, ms | Initial RSS, MiB | Peak RSS, MiB | XLSX, bytes |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| I5 | alternating | open_read | normal | — | — | 5/5 | 3355.535 [3230.005–3681.400] | — | 28.172 [28.000–28.250] | 174.262 [173.949–174.371] | — |
| I5 | alternating | open_edit | normal | — | — | 5/5 | 3266.190 [3146.324–3459.070] | — | 28.043 [27.973–28.137] | 174.242 [173.645–174.438] | — |
| I5 | alternating | save | normal | — | — | 5/5 | 1026.280 [1013.087–1045.684] | — | 134.125 [133.945–134.148] | 174.371 [174.156–174.500] | 2243204.000 [2243204.000–2243204.000] |
| I5 | alternating | save_edit | normal | — | — | 5/5 | 1473.056 [1454.082–1553.278] | — | 134.109 [133.895–134.133] | 174.152 [174.129–174.414] | 2225537.000 [2225537.000–2225537.000] |

## Reproduction

Run from the repository root in an environment with the verified release wheel. Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case I5 --variant normal --series pre001-i5-normal --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --reference o20-complete-i5-normal
python benchmarks/run.py --summary pre001-i5-normal
```
