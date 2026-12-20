# O20 · o20-fix-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 151.362 | 150.811 | 33.457 | 37.797 | 6.721 | 0.005 | 144.293 | 296287.000 |
| repeated | 40 | 154.949 | 154.985 | 30.609 | 34.391 | 9.341 | 0.003 | 145.366 | 328229.000 |
| unique | 40 | 115.120 | 114.477 | 36.793 | 41.938 | 10.921 | 0.010 | 103.282 | 348718.000 |
| mixed | 40 | 143.955 | 144.108 | 32.418 | 37.121 | 8.311 | 0.003 | 135.431 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-fix-c1 --wheel target/o20/fix/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-fix-c1
```
