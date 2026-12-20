# O20 · o20-t1-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| template | 8 | 87.291 | 87.595 | 29.016 | 39.129 | 18.533 | 8.914 | 58.741 | 85800.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-t1-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes template --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-t1-ctrl
```
