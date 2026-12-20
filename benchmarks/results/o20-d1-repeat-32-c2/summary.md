# O20 · o20-d1-repeat-32-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 164.117 | 160.343 | 30.910 | 35.625 | 8.761 | 0.004 | 154.291 | 326317.000 |
| aware | 32 | 495.933 | 495.080 | 29.215 | 34.117 | 383.644 | 0.004 | 109.697 | 228558.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-32-c2 --wheel target/o20/d1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-32-c2
```
