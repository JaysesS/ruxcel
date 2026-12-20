# O20 · o20-a2-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 190.084 | 189.223 | 30.867 | 35.746 | 65.813 | 0.003 | 123.849 | 326317.000 |
| unique | 32 | 122.254 | 122.263 | 34.465 | 38.969 | 9.086 | 0.004 | 112.771 | 280210.000 |
| repeated | 32 | 135.111 | 134.569 | 29.398 | 32.875 | 7.832 | 0.003 | 126.108 | 262778.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-a2-c2 --wheel target/o20/a2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed unique repeated --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-a2-c2
```
