# O20 · o20-t1-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| template | 32 | 330.144 | 329.408 | 30.938 | 61.840 | 66.379 | 37.627 | 227.280 | 326802.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-t1-large-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes template --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-t1-large-ctrl
```
