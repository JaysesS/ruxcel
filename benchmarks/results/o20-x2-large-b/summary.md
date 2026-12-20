# O20 · o20-x2-large-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 160 | 465.890 | 465.627 | 59.062 | 71.805 | 41.670 | 0.003 | 423.914 | 1374501.000 |
| numbers | 160 | 601.343 | 599.695 | 45.848 | 55.105 | 26.334 | 0.003 | 574.685 | 1178317.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-large-b --wheel target/o20/interim/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique numbers --sizes 160 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-large-b
```
