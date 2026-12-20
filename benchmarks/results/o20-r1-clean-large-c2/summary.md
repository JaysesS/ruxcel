# O20 · o20-r1-clean-large-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 32 | 368.006 | 367.817 | 35.457 | 68.273 | 62.048 | 0.003 | 118.195 | 326317.000 |
| edit | 32 | 637.162 | 636.249 | 35.539 | 68.277 | 62.167 | 0.003 | 117.942 | 326367.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-large-c2 --wheel target/o20/r1-clean/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-large-c2
```
