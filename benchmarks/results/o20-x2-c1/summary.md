# O20 · o20-x2-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 157.926 | 157.130 | 33.621 | 37.887 | 7.146 | 0.003 | 149.936 | 296286.000 |
| repeated | 40 | 170.042 | 170.119 | 30.703 | 34.426 | 10.189 | 0.003 | 158.884 | 328229.000 |
| unique | 40 | 114.876 | 114.881 | 36.863 | 41.938 | 11.130 | 0.003 | 103.832 | 348717.000 |
| mixed | 40 | 151.643 | 151.497 | 32.559 | 37.180 | 8.844 | 0.004 | 142.429 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-c1 --wheel target/o20/x2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-c1
```
