# O20 · o20-d1-repeat-8-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 8 | 42.106 | 42.311 | 29.012 | 32.289 | 2.189 | 0.004 | 39.282 | 85314.000 |
| aware | 8 | 112.923 | 113.062 | 28.621 | 32.352 | 87.425 | 0.004 | 25.650 | 60963.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-8-c2 --wheel target/o20/d1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-8-c2
```
