# O20 · o20-trace-interim

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 80 | 333.843 | 333.515 | 37.258 | 43.039 | 16.923 | 0.091 | 316.075 | 587491.000 |
| repeated | 80 | 378.527 | 378.457 | 31.359 | 35.969 | 28.418 | 0.097 | 349.578 | 655184.000 |
| unique | 80 | 281.000 | 281.092 | 44.020 | 51.543 | 29.603 | 0.098 | 250.869 | 691185.000 |
| mixed | 80 | 319.178 | 318.306 | 35.199 | 41.949 | 21.879 | 0.092 | 296.735 | 807024.000 |
| read | 80 | 1021.434 | 1020.899 | 41.875 | 109.082 | 21.812 | 0.101 | 291.133 | 807024.000 |
| edit | 80 | 1809.769 | 1808.553 | 41.578 | 108.539 | 21.541 | 0.091 | 292.743 | 807104.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-trace-interim --wheel target/o20/diag-interim/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented d49404e997d3a03ea313265e2d069355906eff561bd282fac91960fe4bfdf3a8 --modes numbers repeated unique mixed read edit --sizes 80
python benchmarks/results/o20/probe.py --summary o20-trace-interim
```
