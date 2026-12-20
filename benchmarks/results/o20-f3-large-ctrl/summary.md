# O20 · o20-f3-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 442.802 | 442.684 | 30.914 | 75.496 | 62.830 | 0.028 | 378.828 | 355283.000 |
| mixed | 32 | 180.961 | 180.789 | 30.875 | 35.832 | 62.037 | 0.003 | 118.895 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f3-large-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f3-large-ctrl
```
