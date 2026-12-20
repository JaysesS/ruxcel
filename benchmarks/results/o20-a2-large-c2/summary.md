# O20 · o20-a2-large-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 160 | 951.955 | 951.169 | 40.953 | 52.664 | 327.773 | 0.003 | 619.609 | 1599081.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-a2-large-c2 --wheel target/o20/a2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed --sizes 160 --paired
python benchmarks/results/o20/probe.py --summary o20-a2-large-c2
```
