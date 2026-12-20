# O20 · o20-lifetime-final

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| repeat | 8 | 3491.620 | 3487.907 | 29.637 | 50.625 | 1.901 | 0.089 | 28.728 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-lifetime-final --wheel target/o20/diag-final/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented a5a5180e96d942a85d1a7d69f8f13619c431658e73f4d745ed633d368eed8021 --modes repeat --sizes 8
python benchmarks/results/o20/probe.py --summary o20-lifetime-final
```
