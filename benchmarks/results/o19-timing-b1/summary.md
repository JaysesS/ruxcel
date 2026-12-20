# O19 · o19-timing-b1

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| repeated | 100000 | chunks | 3354.803 [3290.420–3634.485] | 53.957 [53.941–54.137] | 132.109 [131.918–132.219] | 78.059 [77.961–78.211] | 6261470.000 [6261470.000–6261471.000] |

```bash
python benchmarks/results/o19/fixed.py --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o19-timing-b1 --reference o19-big-b --profiles repeated --modes chunks --rows 100000
python benchmarks/results/o19/fixed.py --summary o19-timing-b1
```
