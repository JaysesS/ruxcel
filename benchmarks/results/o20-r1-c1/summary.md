# O20 · o20-r1-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 8 | 106.121 | 106.121 | 32.445 | 40.656 | 18.747 | 0.003 | 33.263 | 85314.000 |
| edit | 8 | 178.766 | 178.775 | 32.492 | 40.711 | 17.758 | 0.003 | 32.494 | 85378.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-c1 --wheel target/o20/r1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-c1
```
