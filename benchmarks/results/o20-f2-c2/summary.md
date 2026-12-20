# O20 · o20-f2-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 52.069 | 52.245 | 29.086 | 32.551 | 19.024 | 0.031 | 33.321 | 85334.000 |
| mixed | 8 | 54.633 | 55.021 | 29.156 | 32.695 | 19.224 | 0.003 | 35.049 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f2-c2 --wheel target/o20/f2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f2-c2
```
