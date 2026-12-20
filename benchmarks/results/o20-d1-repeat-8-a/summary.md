# O20 · o20-d1-repeat-8-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 8 | 65.705 | 65.891 | 29.043 | 32.566 | 24.431 | 0.004 | 40.448 | 85314.000 |
| aware | 8 | 219.333 | 218.493 | 28.664 | 32.234 | 184.446 | 0.005 | 30.920 | 60963.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-8-a --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-8-a
```
