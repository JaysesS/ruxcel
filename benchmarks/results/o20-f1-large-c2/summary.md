# O20 · o20-f1-large-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 194.868 | 194.902 | 32.109 | 36.027 | 66.512 | 0.029 | 122.298 | 326327.000 |
| mixed | 32 | 176.807 | 176.695 | 32.172 | 36.094 | 61.564 | 0.003 | 114.948 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-large-c2 --wheel target/o20/f1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-large-c2
```
