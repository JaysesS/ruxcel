# O20 · o20-trace-complete

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 80 | 329.571 | 329.428 | 38.043 | 43.523 | 16.753 | 0.094 | 312.310 | 587491.000 |
| repeated | 80 | 326.695 | 326.795 | 31.926 | 35.902 | 26.803 | 0.089 | 299.340 | 655184.000 |
| unique | 80 | 237.604 | 237.687 | 44.598 | 51.637 | 28.585 | 0.088 | 208.552 | 691184.000 |
| mixed | 80 | 292.327 | 292.248 | 35.785 | 41.789 | 20.869 | 0.087 | 270.964 | 807025.000 |
| read | 80 | 983.822 | 983.230 | 41.621 | 108.926 | 20.664 | 0.090 | 269.096 | 807025.000 |
| edit | 80 | 1686.876 | 1684.813 | 41.418 | 108.418 | 20.328 | 0.089 | 270.734 | 807104.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-trace-complete --wheel target/o20/diag-complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 516d6289dd1fcb547fcc7ef6c89adccf1ca4bd617b3dd37cb8681ef0486200f7 --modes numbers repeated unique mixed read edit --sizes 80
python benchmarks/results/o20/probe.py --summary o20-trace-complete
```
