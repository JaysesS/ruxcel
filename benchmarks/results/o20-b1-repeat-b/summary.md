# O19 · o20-b1-repeat-b

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| mixed | 10000 | chunks | 428.261 [426.377–458.782] | 34.750 [34.672–34.836] | 42.320 [42.125–42.348] | 7.512 [7.449–7.570] | 788040.000 [788040.000–788041.000] |

```bash
python benchmarks/results/o19/fixed.py --series o20-b1-repeat-b --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --profiles mixed --modes chunks
python benchmarks/results/o19/fixed.py --summary o20-b1-repeat-b
```
