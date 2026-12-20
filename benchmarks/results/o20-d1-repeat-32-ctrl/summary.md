# O20 · o20-d1-repeat-32-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 202.392 | 202.384 | 30.879 | 35.848 | 70.555 | 0.003 | 131.589 | 326317.000 |
| aware | 32 | 503.397 | 503.205 | 29.285 | 34.184 | 417.490 | 0.004 | 88.934 | 228558.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-32-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-32-ctrl
```
