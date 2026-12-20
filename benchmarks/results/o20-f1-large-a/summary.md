# O20 · o20-f1-large-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 446.773 | 445.585 | 30.863 | 75.457 | 64.423 | 0.028 | 381.952 | 355283.000 |
| mixed | 32 | 181.368 | 181.704 | 30.867 | 35.750 | 63.372 | 0.003 | 119.464 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-large-a --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-large-a
```
