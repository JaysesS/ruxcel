# O20 · o20-lifetime-accepted

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика, мс и МиБ. Для read только open_read_bytes, edit до bytes, scan до конца.
Для остальных от создания книги до результата. VmHWM включает подготовку.
Подэтапы в raw, порядок и число повторов в manifest.

| Вход | k | Время | CPU | Вход | Пик | Запись | Изменение | Экспорт | XLSX |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| repeat | 8 | 3467.702 | 3457.300 | 30.066 | 48.250 | 1.837 | 0.078 | 28.569 | 85313.000 |

```bash
python benchmarks/results/o20/probe.py --series o20-lifetime-accepted --wheel target/o20/diag-accepted/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --instrumented 99d55c8d66862439ec8c4c116c6306bc9392ce1441b6a4d2cfe6476bc0f24c19 --modes repeat --sizes 8
python benchmarks/results/o20/probe.py --summary o20-lifetime-accepted
```
