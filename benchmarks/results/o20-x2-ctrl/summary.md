# O20 · o20-x2-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 159.610 | 159.669 | 33.117 | 38.016 | 6.774 | 0.003 | 152.416 | 296286.000 |
| repeated | 40 | 159.927 | 160.082 | 30.121 | 34.344 | 9.301 | 0.003 | 150.681 | 328230.000 |
| unique | 40 | 120.156 | 120.349 | 36.453 | 42.082 | 10.891 | 0.004 | 109.301 | 348717.000 |
| mixed | 40 | 149.713 | 149.853 | 32.031 | 37.242 | 8.630 | 0.003 | 140.450 | 406863.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-ctrl --wheel target/o20/interim/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-ctrl
```
