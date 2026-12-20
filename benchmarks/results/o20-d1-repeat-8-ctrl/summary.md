# O20 · o20-d1-repeat-8-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 8 | 65.741 | 65.473 | 28.957 | 32.539 | 23.926 | 0.004 | 40.880 | 85315.000 |
| aware | 8 | 152.110 | 151.993 | 28.602 | 32.262 | 124.651 | 0.004 | 27.838 | 60963.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-8-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-8-ctrl
```
