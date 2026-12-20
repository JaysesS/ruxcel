# O20 · o20-f1-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 52.904 | 53.040 | 30.230 | 32.727 | 19.713 | 0.027 | 32.753 | 85334.000 |
| mixed | 8 | 51.320 | 51.022 | 30.223 | 32.719 | 18.302 | 0.003 | 32.659 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-c2 --wheel target/o20/f1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-c2
```
