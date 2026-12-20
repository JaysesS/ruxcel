# O20 · o20-r1-clean-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 32 | 375.565 | 375.134 | 35.469 | 68.301 | 63.596 | 0.003 | 118.449 | 326316.000 |
| edit | 32 | 641.276 | 640.505 | 35.535 | 68.227 | 62.117 | 0.003 | 119.261 | 326367.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-large-c1 --wheel target/o20/r1-clean/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-large-c1
```
