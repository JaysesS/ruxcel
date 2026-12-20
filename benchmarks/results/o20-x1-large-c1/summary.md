# O20 · o20-x1-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 40 | 124.188 | 124.220 | 37.086 | 41.793 | 11.126 | 0.004 | 113.309 | 348717.000 |
| mixed | 40 | 218.293 | 218.455 | 32.527 | 36.883 | 78.014 | 0.004 | 139.930 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-large-c1 --wheel target/o20/x1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-large-c1
```
