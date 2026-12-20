# O20 · o20-big-a

[Параметры](manifest.json) · [Процессы](raw.jsonl)

Прервано после обнаружения чужих изменений дерева. Хеш исходников в manifest отражает рабочую копию, wheel соответствует b6626f524d98. Исключено из сравнений.
Фиксированные режимы вне рейтинга W1. От создания книги до bytes.
Медиана [min–max] пяти процессов после прогрева. MiB до валидации.
Прирост — VmHWM минус VmRSS с готовым входом в каждом процессе.

| Профиль | Строк | Режим | мс | Вход | Пик | Прирост | XLSX, байт |
|---|---:|---|---:|---:|---:|---:|---:|
| numbers | 100000 | matrix | Неполная серия | — | — | — | — |
| numbers | 100000 | chunks | Неполная серия | — | — | — | — |
| repeated | 100000 | matrix | Неполная серия | — | — | — | — |
| repeated | 100000 | chunks | Неполная серия | — | — | — | — |
| unique | 100000 | matrix | Неполная серия | — | — | — | — |
| unique | 100000 | chunks | Неполная серия | — | — | — | — |
| mixed | 100000 | matrix | Неполная серия | — | — | — | — |
| mixed | 100000 | chunks | Неполная серия | — | — | — | — |

```bash
python benchmarks/results/o19/fixed.py --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o20-big-a --rows 100000
python benchmarks/results/o19/fixed.py --summary o20-big-a
```
