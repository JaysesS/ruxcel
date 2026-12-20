# O20 · o20-f3-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 48.371 | 48.574 | 29.617 | 32.703 | 17.013 | 0.025 | 30.486 | 85334.000 |
| mixed | 8 | 49.443 | 49.109 | 29.582 | 32.676 | 17.760 | 0.003 | 31.412 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f3-c2 --wheel target/o20/f3/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f3-c2
```
