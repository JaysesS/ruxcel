# O19 · o19-timing-c1

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| repeated | 100000 | chunks | 3308.361 [3302.004–3353.013] | 53.992 [53.859–54.047] | 78.773 [78.648–78.836] | 24.805 [24.602–24.910] | 6261471.000 [6261470.000–6261471.000] |

```bash
python benchmarks/results/o19/fixed.py --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o19-timing-c1 --reference o19-big-a --profiles repeated --modes chunks --rows 100000
python benchmarks/results/o19/fixed.py --summary o19-timing-c1
```
