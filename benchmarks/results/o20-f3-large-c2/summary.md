# O20 · o20-f3-large-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 182.754 | 183.039 | 31.496 | 36.012 | 63.131 | 0.026 | 118.764 | 326327.000 |
| mixed | 32 | 194.094 | 194.260 | 31.449 | 35.980 | 66.947 | 0.003 | 126.520 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f3-large-c2 --wheel target/o20/f3-large/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f3-large-c2
```
