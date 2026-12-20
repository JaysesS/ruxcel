# O19 · o19-timing-c2

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| repeated | 100000 | chunks | 3234.060 [3166.807–3486.939] | 53.930 [53.871–54.039] | 78.773 [78.660–78.828] | 24.789 [24.758–24.898] | 6261470.000 [6261470.000–6261471.000] |

```bash
python benchmarks/results/o19/fixed.py --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o19-timing-c2 --reference o19-big-a --profiles repeated --modes chunks --rows 100000
python benchmarks/results/o19/fixed.py --summary o19-timing-c2
```
