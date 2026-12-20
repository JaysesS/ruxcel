# O20 · o20-f2-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 55.628 | 55.738 | 29.117 | 32.621 | 19.778 | 0.032 | 35.488 | 85333.000 |
| mixed | 8 | 50.029 | 50.193 | 29.172 | 32.637 | 17.703 | 0.003 | 31.858 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f2-c1 --wheel target/o20/f2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f2-c1
```
