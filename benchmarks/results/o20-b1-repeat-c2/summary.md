# O19 · o20-b1-repeat-c2

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| mixed | 10000 | chunks | 455.687 [417.034–463.779] | 34.773 [34.688–34.812] | 42.484 [42.328–42.520] | 7.715 [7.641–7.723] | 788041.000 [788040.000–788041.000] |

```bash
python benchmarks/results/o19/fixed.py --series o20-b1-repeat-c2 --wheel target/o20/b1/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --profiles mixed --modes chunks
python benchmarks/results/o19/fixed.py --summary o20-b1-repeat-c2
```
