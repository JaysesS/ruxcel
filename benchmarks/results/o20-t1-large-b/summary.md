# O20 · o20-t1-large-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| template | 32 | 328.312 | 328.300 | 30.867 | 61.770 | 61.950 | 35.832 | 226.636 | 326802.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-t1-large-b --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes template --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-t1-large-b
```
