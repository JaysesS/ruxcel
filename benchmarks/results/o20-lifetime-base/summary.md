# O20 · o20-lifetime-base

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| repeat | 8 | 4265.198 | 4262.267 | 28.684 | 54.633 | 16.279 | 0.085 | 29.516 | 85315.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-lifetime-base --wheel /home/olshansky/code/devhome/ruxcel/target/o20/lab/target/o20/diag-base/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 075cfd1d6a15558231f7784e25f44bea5a292fdee556937dd8a401414c442684 --modes repeat --sizes 8
python benchmarks/results/o20/probe.py --summary o20-lifetime-base
```
