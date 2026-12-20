# O20 · o20-s1-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| insert | 8 | 60.146 | 60.329 | 28.992 | 34.176 | 18.868 | 1.670 | 38.879 | 85366.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-s1-c1 --wheel target/o20/s1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes insert --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-s1-c1
```
