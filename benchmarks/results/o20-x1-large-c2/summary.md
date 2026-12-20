# O20 · o20-x1-large-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 40 | 126.647 | 126.695 | 37.047 | 41.750 | 10.829 | 0.003 | 115.112 | 348717.000 |
| mixed | 40 | 221.601 | 221.385 | 32.684 | 36.969 | 78.524 | 0.003 | 143.363 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-large-c2 --wheel target/o20/x1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-large-c2
```
