# O20 · o20-t1-c2

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| template | 8 | 54.154 | 53.852 | 29.004 | 32.699 | 19.288 | 0.164 | 34.326 | 85800.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-t1-c2 --wheel target/o20/t1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes template --sizes 8 --paired
python benchmarks/results/o20/probe.py --summary o20-t1-c2
```
