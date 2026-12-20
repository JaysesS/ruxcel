# O20 · o20-x1-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 8 | 28.484 | 28.668 | 31.055 | 33.430 | 2.182 | 0.003 | 25.644 | 74703.000 |
| mixed | 8 | 51.038 | 51.125 | 30.168 | 32.723 | 18.406 | 0.004 | 31.442 | 85314.000 |
| numbers | 8 | 34.621 | 34.772 | 30.359 | 32.480 | 1.306 | 0.003 | 33.164 | 61959.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x1-c2 --wheel target/o20/x1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique mixed numbers --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-x1-c2
```
