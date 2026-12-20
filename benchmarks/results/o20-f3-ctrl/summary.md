# O20 · o20-f3-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 111.680 | 111.676 | 29.012 | 42.332 | 17.235 | 0.026 | 94.367 | 92255.000 |
| mixed | 8 | 50.959 | 50.660 | 29.059 | 32.676 | 18.182 | 0.003 | 31.592 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f3-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f3-ctrl
```
