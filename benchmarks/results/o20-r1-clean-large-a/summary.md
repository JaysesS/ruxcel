# O20 · o20-r1-clean-large-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 32 | 405.769 | 405.607 | 35.531 | 68.371 | 63.260 | 0.003 | 117.714 | 326316.000 |
| edit | 32 | 680.220 | 678.104 | 35.438 | 68.215 | 63.450 | 0.003 | 122.419 | 326367.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-large-a --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-large-a
```
