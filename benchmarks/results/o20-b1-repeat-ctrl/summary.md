# O19 · o20-b1-repeat-ctrl

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| mixed | 10000 | chunks | 430.367 [427.519–462.743] | 34.781 [34.707–34.871] | 42.328 [42.082–42.367] | 7.547 [7.375–7.559] | 788041.000 [788041.000–788042.000] |

```bash
python benchmarks/results/o19/fixed.py --series o20-b1-repeat-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --profiles mixed --modes chunks
python benchmarks/results/o19/fixed.py --summary o20-b1-repeat-ctrl
```
