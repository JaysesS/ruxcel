# O20 · o20-f2-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 451.565 | 451.354 | 30.887 | 75.395 | 65.621 | 0.036 | 385.389 | 355283.000 |
| mixed | 32 | 183.858 | 183.636 | 30.855 | 35.844 | 63.612 | 0.003 | 120.420 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f2-large-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f2-large-ctrl
```
