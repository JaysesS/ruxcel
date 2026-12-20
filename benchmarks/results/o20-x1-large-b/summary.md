# O20 · o20-x1-large-b

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 40 | 149.400 | 148.804 | 35.984 | 41.699 | 10.213 | 0.003 | 138.444 | 348716.000 |
| mixed | 40 | 229.202 | 228.891 | 31.445 | 36.934 | 81.038 | 0.003 | 148.067 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-large-b --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-large-b
```
