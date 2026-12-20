# O20 · o20-r1-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 8 | 104.792 | 104.793 | 32.402 | 40.605 | 18.268 | 0.003 | 32.552 | 85314.000 |
| edit | 8 | 175.274 | 175.009 | 32.363 | 40.582 | 18.712 | 0.003 | 32.692 | 85378.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-ctrl
```
