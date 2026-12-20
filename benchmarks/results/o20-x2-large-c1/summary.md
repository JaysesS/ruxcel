# O20 · o20-x2-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 160 | 432.894 | 432.824 | 59.469 | 71.449 | 42.441 | 0.003 | 390.607 | 1374501.000 |
| numbers | 160 | 564.905 | 564.768 | 46.387 | 54.930 | 26.362 | 0.003 | 538.749 | 1178316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-large-c1 --wheel target/o20/x2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique numbers --sizes 160 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-large-c1
```
