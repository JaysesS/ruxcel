# O20 · o20-x2-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 158.265 | 158.619 | 33.582 | 37.855 | 7.071 | 0.003 | 150.992 | 296286.000 |
| repeated | 40 | 155.344 | 155.251 | 30.582 | 34.301 | 9.451 | 0.003 | 145.852 | 328230.000 |
| unique | 40 | 112.496 | 112.831 | 36.863 | 42.055 | 10.445 | 0.003 | 101.800 | 348718.000 |
| mixed | 40 | 140.751 | 140.915 | 32.547 | 37.258 | 7.998 | 0.003 | 132.233 | 406863.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-c2 --wheel target/o20/x2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-c2
```
