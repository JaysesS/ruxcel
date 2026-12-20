# O20 · o20-f3-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| formula | 32 | 195.838 | 195.926 | 31.508 | 35.969 | 67.585 | 0.027 | 126.872 | 326327.000 |
| mixed | 32 | 182.186 | 182.390 | 31.445 | 35.938 | 63.479 | 0.003 | 118.382 | 326316.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-f3-large-c1 --wheel target/o20/f3-large/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes formula mixed --sizes 32 --paired
python benchmarks/results/o20/probe.py --summary o20-f3-large-c1
```
