# O20 · o20-a2-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 198.093 | 198.253 | 30.902 | 35.941 | 70.299 | 0.003 | 127.409 | 326316.000 |
| unique | 32 | 128.608 | 128.066 | 34.379 | 38.949 | 9.212 | 0.003 | 118.782 | 280209.000 |
| repeated | 32 | 136.758 | 136.694 | 29.367 | 32.836 | 8.245 | 0.003 | 127.922 | 262777.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-a2-a --wheel target/o20/a1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed unique repeated --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-a2-a
```
