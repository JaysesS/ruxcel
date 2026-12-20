# O20 · o20-x2-large-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 160 | 462.369 | 462.301 | 59.008 | 71.738 | 41.507 | 0.003 | 420.350 | 1374501.000 |
| numbers | 160 | 603.826 | 603.858 | 45.941 | 55.117 | 25.862 | 0.003 | 577.665 | 1178316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-large-a --wheel target/o20/interim/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique numbers --sizes 160 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-large-a
```
