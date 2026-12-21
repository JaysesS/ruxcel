# Ruxcel 0.1.0 · pre001-i5-control

Sources `2000c63c993c`, Linux x86_64, CPython 3.14.0. [Environment](manifest.json) · [Processes](raw.jsonl).

Each scenario uses one warmup followed by five measurements in separate processes. Values show the median [min–max]. RSS includes setup and native allocations before validation. Statistics exclude incomplete series. Desktop Excel acceptance was deferred.

I5. The benchmark times opening and saving a workbook with three sheets, Data1–Data3, to a new file. For save_edit, only Data2!A3 changes before timing. Hashing the source with SHA-256 warms the file cache. All decompressed parts were checked against the reference. Warmup saves were also reopened.

| Scenario | Profile | Mode | Input | Metadata | Batch size | Passed | Time, ms | First row, ms | Initial RSS, MiB | Peak RSS, MiB | XLSX, bytes |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| I5 | alternating | open_read | control | — | — | 5/5 | 5.633 [5.078–6.056] | — | 28.203 [28.078–28.277] | 30.922 [30.797–30.996] | — |
| I5 | alternating | open_edit | control | — | — | 5/5 | 6.170 [5.467–7.144] | — | 28.090 [28.078–28.211] | 30.809 [30.797–30.930] | — |
| I5 | alternating | save | control | — | — | 5/5 | 2.307 [2.162–3.147] | — | 30.832 [30.805–30.895] | 31.020 [30.992–31.082] | 7378.000 [7378.000–7378.000] |
| I5 | alternating | save_edit | control | — | — | 5/5 | 3.223 [2.928–3.573] | — | 30.902 [30.840–31.000] | 31.188 [31.129–31.285] | 7388.000 [7388.000–7388.000] |

## Reproduction

Run from the repository root in an environment with the verified release wheel. Use a fresh series ID for new measurements.

```bash
python benchmarks/run.py --case I5 --variant control --series pre001-i5-control --wheel target/pre001/perf/dist/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --reference o20-complete-i5-control
python benchmarks/run.py --summary pre001-i5-control
```
