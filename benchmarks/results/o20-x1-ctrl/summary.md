# O20 · o20-x1-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 8 | 34.949 | 35.031 | 29.855 | 33.258 | 2.274 | 0.003 | 32.590 | 74703.000 |
| mixed | 8 | 52.468 | 52.636 | 29.035 | 32.617 | 18.750 | 0.003 | 33.454 | 85315.000 |
| numbers | 8 | 35.243 | 35.521 | 29.277 | 32.441 | 1.342 | 0.003 | 33.327 | 61959.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed numbers --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-ctrl
```
