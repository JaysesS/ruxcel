# O20 · o20-x2-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 165.275 | 164.091 | 33.129 | 38.023 | 7.155 | 0.003 | 157.759 | 296287.000 |
| repeated | 40 | 178.236 | 177.594 | 30.141 | 34.367 | 10.213 | 0.003 | 168.026 | 328230.000 |
| unique | 40 | 123.175 | 123.294 | 36.430 | 42.051 | 11.205 | 0.003 | 112.096 | 348718.000 |
| mixed | 40 | 156.493 | 156.646 | 31.926 | 37.227 | 8.662 | 0.003 | 147.306 | 406863.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-a --wheel target/o20/interim/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-a
```
