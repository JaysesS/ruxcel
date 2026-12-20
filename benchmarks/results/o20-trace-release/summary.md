# O20 · o20-trace-release

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 80 | 306.665 | 306.462 | 37.527 | 42.812 | 16.340 | 0.093 | 289.342 | 587491.000 |
| repeated | 80 | 324.973 | 324.280 | 31.352 | 35.410 | 26.898 | 0.091 | 297.345 | 655184.000 |
| unique | 80 | 235.733 | 235.639 | 44.043 | 51.109 | 28.110 | 0.089 | 207.140 | 691184.000 |
| mixed | 80 | 295.012 | 295.091 | 35.152 | 41.238 | 21.438 | 0.091 | 273.053 | 807025.000 |
| read | 80 | 1006.640 | 1005.470 | 41.023 | 108.125 | 21.406 | 0.090 | 272.458 | 807025.000 |
| edit | 80 | 1682.781 | 1681.926 | 41.156 | 108.078 | 21.645 | 0.097 | 265.983 | 807105.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-trace-release --wheel target/o20/diag-release/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 31b70b1053ad0d4304156c617239381f3c458f6ac07e8f1c7d72fba7af29dfc5 --modes numbers repeated unique mixed read edit --sizes 80
python benchmarks/results/o20/probe.py --summary o20-trace-release
```
