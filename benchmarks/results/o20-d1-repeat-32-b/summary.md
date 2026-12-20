# O20 · o20-d1-repeat-32-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 301.987 | 301.046 | 30.875 | 35.758 | 119.145 | 0.005 | 183.969 | 326316.000 |
| aware | 32 | 545.115 | 543.879 | 29.250 | 34.219 | 451.694 | 0.004 | 97.773 | 228559.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-32-b --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-32-b
```
