# O20 · o20-x1-large-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 40 | 151.118 | 149.972 | 35.891 | 41.547 | 10.911 | 0.004 | 139.556 | 348718.000 |
| mixed | 40 | 246.602 | 246.649 | 31.547 | 37.008 | 86.502 | 0.004 | 159.298 | 406863.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-large-a --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-large-a
```
