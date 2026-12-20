# O20 · o20-a2-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| mixed | 160 | 895.758 | 895.383 | 41.004 | 52.629 | 315.392 | 0.003 | 581.183 | 1599080.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-a2-large-c1 --wheel target/o20/a2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes mixed --sizes 160 --paired
python benchmarks/results/o20/probe.py --summary o20-a2-large-c1
```
