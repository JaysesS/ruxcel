# O20 · o20-r1-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 8 | 105.999 | 105.970 | 32.355 | 40.570 | 17.933 | 0.003 | 32.592 | 85315.000 |
| edit | 8 | 172.107 | 171.814 | 32.469 | 40.684 | 17.510 | 0.004 | 31.880 | 85379.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-c2 --wheel target/o20/r1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-c2
```
