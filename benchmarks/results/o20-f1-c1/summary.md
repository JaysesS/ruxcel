# O20 · o20-f1-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 8 | 52.234 | 52.590 | 30.180 | 32.672 | 19.026 | 0.029 | 32.722 | 85334.000 |
| mixed | 8 | 52.943 | 53.143 | 30.293 | 32.789 | 19.271 | 0.003 | 33.321 | 85314.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f1-c1 --wheel target/o20/f1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-f1-c1
```
