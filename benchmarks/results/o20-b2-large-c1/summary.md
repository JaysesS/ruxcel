# O20 · o20-b2-large-c1

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 150.648 | 150.597 | 32.738 | 37.109 | 6.684 | 0.003 | 143.501 | 296286.000 |
| repeated | 40 | 155.584 | 155.397 | 29.777 | 33.484 | 9.678 | 0.003 | 145.328 | 328229.000 |
| unique | 40 | 116.729 | 116.779 | 36.012 | 41.113 | 11.587 | 0.003 | 104.818 | 348718.000 |
| mixed | 40 | 141.763 | 141.852 | 31.688 | 36.277 | 8.549 | 0.003 | 132.747 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-b2-large-c1 --wheel target/o20/b2-large/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-b2-large-c1
```
