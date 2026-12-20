# O20 · o20-trace-accepted

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 80 | 305.812 | 305.645 | 37.750 | 43.230 | 15.141 | 0.091 | 290.161 | 587489.000 |
| repeated | 80 | 324.908 | 324.491 | 31.980 | 35.875 | 26.879 | 0.092 | 297.536 | 655183.000 |
| unique | 80 | 237.765 | 237.318 | 44.449 | 51.488 | 28.562 | 0.086 | 208.723 | 691184.000 |
| mixed | 80 | 287.523 | 287.474 | 35.809 | 41.691 | 21.067 | 0.087 | 265.968 | 807023.000 |
| read | 80 | 985.425 | 984.959 | 41.652 | 108.676 | 21.635 | 0.089 | 290.066 | 807023.000 |
| edit | 80 | 1674.857 | 1674.287 | 41.711 | 108.504 | 20.747 | 0.088 | 264.770 | 807103.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-trace-accepted --wheel target/o20/diag-accepted/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 99d55c8d66862439ec8c4c116c6306bc9392ce1441b6a4d2cfe6476bc0f24c19 --modes numbers repeated unique mixed read edit --sizes 80
python benchmarks/results/o20/probe.py --summary o20-trace-accepted
```
