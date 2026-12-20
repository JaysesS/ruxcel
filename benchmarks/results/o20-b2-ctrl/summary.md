# O20 · o20-b2-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 8 | 31.127 | 31.513 | 29.980 | 33.258 | 1.645 | 0.003 | 29.300 | 85315.000 |
| unique | 8 | 24.582 | 24.729 | 30.781 | 34.113 | 2.101 | 0.003 | 22.361 | 74703.000 |
| numbers | 8 | 31.866 | 32.214 | 30.152 | 33.215 | 1.257 | 0.003 | 30.421 | 61959.000 |
| read | 8 | 94.267 | 94.121 | 33.148 | 40.887 | 1.656 | 0.002 | 29.142 | 85315.000 |
| edit | 8 | 163.178 | 162.724 | 33.273 | 41.016 | 1.662 | 0.003 | 29.008 | 85379.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-b2-ctrl --wheel target/o20/final/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed unique numbers read edit --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-b2-ctrl
```
