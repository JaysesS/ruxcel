# O20 · o20-d1-repeat-8-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 8 | 104.587 | 100.285 | 29.035 | 32.488 | 44.471 | 0.006 | 57.937 | 85314.000 |
| aware | 8 | 161.895 | 161.853 | 28.648 | 32.176 | 132.018 | 0.004 | 28.112 | 60963.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-8-b --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-8-b
```
