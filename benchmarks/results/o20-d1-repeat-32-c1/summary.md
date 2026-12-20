# O20 · o20-d1-repeat-32-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 32 | 160.661 | 160.553 | 30.785 | 35.441 | 9.271 | 0.004 | 150.861 | 326317.000 |
| aware | 32 | 444.523 | 444.465 | 29.223 | 34.211 | 338.810 | 0.004 | 100.150 | 228558.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-d1-repeat-32-c1 --wheel target/o20/d1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed aware --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-d1-repeat-32-c1
```
