# O20 · o20-f1-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 180.272 | 180.403 | 32.105 | 35.965 | 62.402 | 0.029 | 116.708 | 326327.000 |
| mixed | 32 | 180.829 | 180.607 | 32.133 | 36.051 | 63.816 | 0.004 | 116.689 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-large-c1 --wheel target/o20/f1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-large-c1
```
