# O20 · o20-d1-repeat-32-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 244.874 | 245.250 | 30.844 | 35.672 | 80.221 | 0.004 | 160.531 | 326316.000 |
| aware | 32 | 578.698 | 578.920 | 29.328 | 34.312 | 476.486 | 0.004 | 110.011 | 228558.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-32-a --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-32-a
```
