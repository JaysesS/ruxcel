# O20 · o20-lifetime-release

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| repeat | 8 | 3704.212 | 3699.186 | 29.578 | 48.438 | 1.970 | 0.086 | 28.819 | 85315.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-lifetime-release --wheel target/o20/diag-release/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 31b70b1053ad0d4304156c617239381f3c458f6ac07e8f1c7d72fba7af29dfc5 --modes repeat --sizes 8
python benchmarks/results/o20/probe.py --summary o20-lifetime-release
```
