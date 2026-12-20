# O20 · o20-t1-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| template | 32 | 194.297 | 194.671 | 30.836 | 35.855 | 66.078 | 0.211 | 126.050 | 326802.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-t1-large-c1 --wheel target/o20/t1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes template --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-t1-large-c1
```
