# O20 · o20-f1-large-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 441.144 | 441.071 | 30.852 | 75.449 | 64.093 | 0.028 | 378.581 | 355283.000 |
| mixed | 32 | 198.581 | 198.604 | 30.934 | 35.871 | 69.711 | 0.004 | 128.352 | 326315.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-large-b --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-large-b
```
