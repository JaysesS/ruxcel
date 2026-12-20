# O20 · o20-x2-large-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 160 | 463.879 | 463.680 | 59.621 | 71.617 | 44.989 | 0.003 | 418.623 | 1374501.000 |
| numbers | 160 | 563.553 | 562.993 | 46.430 | 54.992 | 25.686 | 0.003 | 535.354 | 1178317.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-large-c2 --wheel target/o20/x2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique numbers --sizes 160 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-large-c2
```
