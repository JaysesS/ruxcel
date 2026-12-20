# O19 · o20-b1-repeat-c1

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| mixed | 10000 | chunks | 430.538 [428.437–476.667] | 34.715 [34.621–34.832] | 42.277 [42.215–42.555] | 7.625 [7.551–7.723] | 788041.000 [788040.000–788041.000] |

```bash
python benchmarks/results/o19/fixed.py --series o20-b1-repeat-c1 --wheel target/o20/b1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --profiles mixed --modes chunks
python benchmarks/results/o19/fixed.py --summary o20-b1-repeat-c1
```
