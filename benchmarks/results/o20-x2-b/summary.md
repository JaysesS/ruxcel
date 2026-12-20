# O20 · o20-x2-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 158.356 | 158.375 | 33.023 | 37.922 | 7.208 | 0.003 | 150.763 | 296287.000 |
| repeated | 40 | 164.736 | 164.650 | 30.016 | 34.238 | 9.610 | 0.003 | 155.245 | 328230.000 |
| unique | 40 | 120.844 | 120.131 | 36.336 | 42.023 | 11.158 | 0.003 | 109.306 | 348718.000 |
| mixed | 40 | 149.527 | 149.620 | 32.035 | 37.238 | 8.970 | 0.003 | 140.380 | 406863.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-b --wheel target/o20/interim/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-b
```
