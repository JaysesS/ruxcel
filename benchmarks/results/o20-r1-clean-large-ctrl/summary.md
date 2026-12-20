# O20 · o20-r1-clean-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| read | 32 | 431.933 | 431.744 | 35.602 | 68.426 | 66.611 | 0.003 | 127.153 | 326316.000 |
| edit | 32 | 710.476 | 710.194 | 35.586 | 68.375 | 65.822 | 0.003 | 126.628 | 326368.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-r1-clean-large-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes read edit --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-r1-clean-large-ctrl
```
