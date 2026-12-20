# O20 · o20-f2-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 109.724 | 109.654 | 28.996 | 42.406 | 18.128 | 0.027 | 91.432 | 92255.000 |
| mixed | 8 | 52.470 | 51.952 | 29.000 | 32.570 | 18.593 | 0.003 | 33.447 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f2-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f2-ctrl
```
