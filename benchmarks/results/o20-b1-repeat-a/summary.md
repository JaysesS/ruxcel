# O19 · o20-b1-repeat-a

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| mixed | 10000 | chunks | 427.879 [421.875–474.150] | 34.727 [34.637–34.844] | 42.215 [42.078–42.410] | 7.551 [7.355–7.578] | 788041.000 [788041.000–788042.000] |

```bash
python benchmarks/results/o19/fixed.py --series o20-b1-repeat-a --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --profiles mixed --modes chunks
python benchmarks/results/o19/fixed.py --summary o20-b1-repeat-a
```
