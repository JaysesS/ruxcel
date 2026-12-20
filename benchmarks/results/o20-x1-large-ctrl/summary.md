# O20 · o20-x1-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 40 | 150.191 | 150.003 | 35.930 | 41.652 | 10.496 | 0.004 | 139.585 | 348717.000 |
| mixed | 40 | 228.671 | 228.718 | 31.477 | 36.984 | 79.581 | 0.003 | 149.175 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-large-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-large-ctrl
```
