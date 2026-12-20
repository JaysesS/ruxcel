# O20 · o20-lifetime-complete

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| repeat | 8 | 3667.155 | 3663.986 | 30.055 | 48.965 | 1.975 | 0.092 | 29.167 | 85315.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-lifetime-complete --wheel target/o20/diag-complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 516d6289dd1fcb547fcc7ef6c89adccf1ca4bd617b3dd37cb8681ef0486200f7 --modes repeat --sizes 8
python benchmarks/results/o20/probe.py --summary o20-lifetime-complete
```
