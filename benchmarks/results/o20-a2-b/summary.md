# O20 · o20-a2-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 190.129 | 190.210 | 30.922 | 35.832 | 65.762 | 0.003 | 124.021 | 326316.000 |
| unique | 32 | 123.990 | 123.967 | 34.457 | 39.039 | 8.963 | 0.003 | 114.446 | 280209.000 |
| repeated | 32 | 134.922 | 134.911 | 29.371 | 32.797 | 7.880 | 0.003 | 126.762 | 262777.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-a2-b --wheel target/o20/a1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed unique repeated --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-a2-b
```
