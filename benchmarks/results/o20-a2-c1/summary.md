# O20 · o20-a2-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 189.525 | 189.271 | 30.957 | 35.832 | 65.968 | 0.005 | 124.630 | 326317.000 |
| unique | 32 | 126.555 | 125.784 | 34.395 | 38.977 | 9.030 | 0.004 | 116.163 | 280210.000 |
| repeated | 32 | 139.581 | 139.734 | 29.367 | 32.828 | 7.778 | 0.003 | 131.651 | 262777.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-a2-c1 --wheel target/o20/a2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed unique repeated --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-a2-c1
```
