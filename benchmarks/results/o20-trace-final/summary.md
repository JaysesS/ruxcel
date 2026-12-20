# O20 · o20-trace-final

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 80 | 328.108 | 328.102 | 37.492 | 43.215 | 16.483 | 0.113 | 310.716 | 587491.000 |
| repeated | 80 | 346.348 | 346.313 | 31.434 | 35.809 | 28.319 | 0.094 | 317.532 | 655184.000 |
| unique | 80 | 243.650 | 243.456 | 44.020 | 51.367 | 28.777 | 0.089 | 214.336 | 691185.000 |
| mixed | 80 | 311.458 | 311.093 | 35.203 | 41.762 | 22.153 | 0.098 | 288.749 | 807024.000 |
| read | 80 | 1074.910 | 1073.885 | 41.668 | 108.898 | 21.914 | 0.097 | 287.619 | 807024.000 |
| edit | 80 | 1818.104 | 1816.500 | 41.766 | 108.879 | 21.923 | 0.096 | 287.449 | 807104.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-trace-final --wheel target/o20/diag-final/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented a5a5180e96d942a85d1a7d69f8f13619c431658e73f4d745ed633d368eed8021 --modes numbers repeated unique mixed read edit --sizes 80
python benchmarks/results/o20/probe.py --summary o20-trace-final
```
