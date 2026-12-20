# O20 · o20-r1-clean-large-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 32 | 436.634 | 436.443 | 35.461 | 68.305 | 70.385 | 0.003 | 129.586 | 326316.000 |
| edit | 32 | 667.100 | 666.874 | 35.477 | 68.289 | 61.595 | 0.003 | 117.639 | 326367.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-large-b --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-large-b
```
