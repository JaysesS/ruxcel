# O20 · o20-b2-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 159.071 | 159.199 | 33.609 | 37.949 | 7.259 | 0.003 | 151.492 | 296287.000 |
| repeated | 40 | 164.523 | 164.665 | 30.570 | 34.359 | 9.949 | 0.004 | 153.937 | 328230.000 |
| unique | 40 | 120.453 | 120.913 | 36.906 | 42.090 | 11.180 | 0.003 | 108.700 | 348718.000 |
| mixed | 40 | 141.728 | 141.880 | 32.492 | 37.188 | 8.533 | 0.003 | 132.223 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-b2-large-ctrl --wheel target/o20/final/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-b2-large-ctrl
```
