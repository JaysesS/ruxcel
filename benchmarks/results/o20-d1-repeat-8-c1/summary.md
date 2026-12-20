# O20 · o20-d1-repeat-8-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 8 | 48.559 | 47.605 | 29.008 | 32.289 | 2.320 | 0.004 | 45.595 | 85314.000 |
| aware | 8 | 123.724 | 123.963 | 28.582 | 32.250 | 95.650 | 0.006 | 27.672 | 60963.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-8-c1 --wheel target/o20/d1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-8-c1
```
