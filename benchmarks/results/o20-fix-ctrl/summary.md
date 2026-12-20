# O20 · o20-fix-ctrl

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 40 | 151.581 | 151.643 | 33.570 | 37.836 | 6.983 | 0.003 | 144.305 | 296287.000 |
| repeated | 40 | 152.305 | 152.387 | 30.586 | 34.312 | 9.228 | 0.003 | 142.653 | 328229.000 |
| unique | 40 | 115.269 | 115.451 | 36.859 | 41.941 | 11.030 | 0.003 | 103.930 | 348717.000 |
| mixed | 40 | 148.607 | 148.729 | 32.426 | 37.242 | 9.265 | 0.003 | 139.239 | 406862.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-fix-ctrl --wheel target/o20/x2/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --modes numbers repeated unique mixed --sizes 40 --paired
python benchmarks/results/o20/probe.py --summary o20-fix-ctrl
```
