# O20 · o20-fix-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 151.635 | 151.804 | 33.594 | 37.930 | 7.061 | 0.003 | 144.418 | 296286.000 |
| repeated | 40 | 160.301 | 159.975 | 30.508 | 34.293 | 9.871 | 0.003 | 150.039 | 328229.000 |
| unique | 40 | 112.575 | 112.637 | 36.820 | 42.012 | 11.139 | 0.003 | 101.245 | 348718.000 |
| mixed | 40 | 142.141 | 142.298 | 32.379 | 37.090 | 8.462 | 0.003 | 133.548 | 406863.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-fix-c2 --wheel target/o20/fix/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-fix-c2
```
