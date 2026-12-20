# O20 · o20-r1-clean-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 8 | 110.425 | 109.491 | 32.348 | 40.551 | 19.427 | 0.003 | 33.969 | 85315.000 |
| edit | 8 | 181.757 | 180.212 | 32.371 | 40.586 | 18.672 | 0.004 | 36.156 | 85379.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-ctrl
```
