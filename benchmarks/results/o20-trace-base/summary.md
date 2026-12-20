# O20 · o20-trace-base

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 80 | 525.454 | 517.870 | 36.508 | 42.223 | 27.364 | 0.191 | 497.038 | 587490.000 |
| repeated | 80 | 455.940 | 455.540 | 30.605 | 35.766 | 34.746 | 0.707 | 419.522 | 655183.000 |
| unique | 80 | 738.988 | 676.099 | 43.234 | 51.641 | 59.685 | 0.881 | 677.278 | 691184.000 |
| mixed | 80 | 713.228 | 712.980 | 34.277 | 42.242 | 261.400 | 0.169 | 451.068 | 807025.000 |
| read | 80 | 1395.034 | 1390.635 | 41.832 | 108.926 | 222.636 | 0.114 | 392.671 | 807025.000 |
| edit | 80 | 2263.456 | 2257.120 | 41.781 | 108.789 | 186.693 | 0.105 | 363.931 | 807105.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-trace-base --wheel target/o20/diag-base/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 075cfd1d6a15558231f7784e25f44bea5a292fdee556937dd8a401414c442684 --modes numbers repeated unique mixed read edit --sizes 80
python benchmarks/results/o20/probe.py --summary o20-trace-base
```
