# Ruxcel 0.1.0 · pre001-i5-stress

Sources `2000c63c993c`, Linux x86_64, CPython 3.14.0. [Environment](manifest.json) · [Processes](raw.jsonl).

Each scenario uses one warmup followed by five measurements in separate processes. Values show the median [min–max]. RSS includes setup and native allocations before validation. Statistics exclude incomplete series. Desktop Excel acceptance was deferred.

I5. The benchmark times opening and saving a workbook with three sheets, Data1–Data3, to a new file. For save_edit, only Data2!A3 changes before timing. Hashing the source with SHA-256 warms the file cache. All decompressed parts were checked against the reference. Warmup saves were also reopened.

| Scenario | Profile | Mode | Input | Metadata | Batch size | Passed | Time, ms | First row, ms | Initial RSS, MiB | Peak RSS, MiB | XLSX, bytes |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| I5 | alternating | open_read | stress | — | — | 5/5 | 32452.778 [31674.489–33926.976] | — | 28.129 [28.098–28.281] | 1079.316 [1078.965–1079.594] | — |
| I5 | alternating | open_edit | stress | — | — | 5/5 | 32763.680 [31649.794–33509.304] | — | 28.148 [28.098–28.289] | 1079.359 [1079.293–1079.523] | — |
| I5 | alternating | save | stress | — | — | 5/5 | 10640.349 [10377.500–10797.647] | — | 807.336 [807.105–807.398] | 1079.371 [1079.066–1079.629] | 22199644.000 [22199644.000–22199644.000] |
| I5 | alternating | save_edit | stress | — | — | 5/5 | 14656.229 [14572.146–15876.860] | — | 807.336 [807.234–807.363] | 1079.250 [1078.914–1079.445] | 22022502.000 [22022502.000–22022502.000] |

## Reproduction

Run from the repository root in an environment with the verified release wheel. Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case I5 --variant stress --series pre001-i5-stress --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --reference o20-complete-i5-stress
python benchmarks/run.py --summary pre001-i5-stress
```
