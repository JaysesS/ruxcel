# O20 · o20-r1-clean-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 8 | 101.229 | 100.933 | 32.395 | 40.613 | 18.549 | 0.003 | 33.742 | 85314.000 |
| edit | 8 | 176.288 | 174.873 | 32.449 | 40.750 | 19.863 | 0.003 | 36.625 | 85378.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-c1 --wheel target/o20/r1-clean/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-c1
```
