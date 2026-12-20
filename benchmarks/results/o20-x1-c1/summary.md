# O20 · o20-x1-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 8 | 29.474 | 29.593 | 31.102 | 33.477 | 2.356 | 0.004 | 26.834 | 74702.000 |
| mixed | 8 | 54.445 | 54.629 | 30.168 | 32.742 | 19.283 | 0.004 | 34.640 | 85315.000 |
| numbers | 8 | 37.029 | 37.290 | 30.273 | 32.391 | 1.375 | 0.003 | 35.448 | 61959.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-c1 --wheel target/o20/x1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed numbers --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-c1
```
