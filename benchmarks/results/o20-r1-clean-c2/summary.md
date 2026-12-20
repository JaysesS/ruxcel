# O20 · o20-r1-clean-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 8 | 103.947 | 103.858 | 32.367 | 40.578 | 19.781 | 0.003 | 35.209 | 85314.000 |
| edit | 8 | 182.278 | 182.229 | 32.340 | 40.645 | 19.127 | 0.003 | 35.444 | 85378.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-c2 --wheel target/o20/r1-clean/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-c2
```
