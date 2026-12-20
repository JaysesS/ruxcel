# O20 · o20-a2-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 185.890 | 186.100 | 30.945 | 35.961 | 63.708 | 0.003 | 121.648 | 326317.000 |
| unique | 32 | 124.233 | 123.340 | 34.402 | 38.980 | 9.126 | 0.004 | 115.117 | 280210.000 |
| repeated | 32 | 133.350 | 133.518 | 29.445 | 32.914 | 7.992 | 0.003 | 125.025 | 262778.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-a2-ctrl --wheel target/o20/a1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed unique repeated --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-a2-ctrl
```
