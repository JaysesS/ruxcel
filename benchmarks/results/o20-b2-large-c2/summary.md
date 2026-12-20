# O20 · o20-b2-large-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 149.209 | 149.272 | 32.793 | 37.172 | 7.040 | 0.003 | 141.870 | 296287.000 |
| repeated | 40 | 158.146 | 158.374 | 29.852 | 33.559 | 9.769 | 0.003 | 147.847 | 328229.000 |
| unique | 40 | 113.875 | 113.983 | 36.043 | 41.148 | 10.895 | 0.003 | 102.581 | 348718.000 |
| mixed | 40 | 141.434 | 141.652 | 31.727 | 36.348 | 8.233 | 0.003 | 132.206 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-b2-large-c2 --wheel target/o20/b2-large/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-b2-large-c2
```
