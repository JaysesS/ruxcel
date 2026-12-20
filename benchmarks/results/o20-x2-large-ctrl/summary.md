# O20 · o20-x2-large-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| unique | 160 | 463.379 | 463.393 | 58.992 | 71.750 | 42.861 | 0.003 | 421.244 | 1374501.000 |
| numbers | 160 | 633.797 | 633.707 | 45.871 | 55.055 | 26.864 | 0.003 | 606.567 | 1178316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-x2-large-ctrl --wheel target/o20/interim/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes unique numbers --sizes 160 --paired
python benchmarks/results/o20/probe.py --summary o20-x2-large-ctrl
```
