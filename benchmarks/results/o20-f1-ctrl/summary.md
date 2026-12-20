# O20 · o20-f1-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 115.633 | 115.558 | 29.070 | 42.359 | 18.580 | 0.028 | 96.648 | 92255.000 |
| mixed | 8 | 56.828 | 56.993 | 29.070 | 32.582 | 20.111 | 0.003 | 36.254 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-ctrl
```
