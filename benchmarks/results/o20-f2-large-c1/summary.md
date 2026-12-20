# O20 · o20-f2-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 187.579 | 186.708 | 30.984 | 35.930 | 65.069 | 0.035 | 121.851 | 326327.000 |
| mixed | 32 | 184.557 | 184.394 | 31.023 | 35.961 | 64.233 | 0.003 | 120.120 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f2-large-c1 --wheel target/o20/f2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f2-large-c1
```
