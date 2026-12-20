# O20 · o20-f3-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 48.105 | 48.298 | 29.613 | 32.688 | 17.147 | 0.026 | 30.641 | 85334.000 |
| mixed | 8 | 49.486 | 49.591 | 29.660 | 32.625 | 17.838 | 0.003 | 31.144 | 85313.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f3-c1 --wheel target/o20/f3/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f3-c1
```
