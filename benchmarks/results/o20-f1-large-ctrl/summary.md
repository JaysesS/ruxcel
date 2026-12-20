# O20 · o20-f1-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 466.591 | 466.567 | 30.863 | 75.320 | 64.805 | 0.029 | 395.651 | 355282.000 |
| mixed | 32 | 180.630 | 180.760 | 30.910 | 35.906 | 62.075 | 0.004 | 118.438 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-large-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-large-ctrl
```
