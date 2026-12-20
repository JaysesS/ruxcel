# W1 · w1-o19-check-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.529 | 31.27 | 6030 | ok |
| numbers | 16 | openpyxl | normal | 7.864 | 34.30 | 5878 | ok |
| numbers | 16 | openpyxl | write_only | 8.076 | 34.17 | 5861 | ok |
| numbers | 16 | ruxcel | chunks | 1.015 | 31.16 | 6030 | ok |
| repeated | 16 | ruxcel | matrix | 1.328 | 31.49 | 6961 | ok |
| repeated | 16 | openpyxl | normal | 7.347 | 34.30 | 6088 | ok |
| repeated | 16 | openpyxl | write_only | 7.713 | 34.17 | 6073 | ok |
| repeated | 16 | ruxcel | chunks | 1.394 | 31.48 | 6960 | ok |
| unique | 16 | ruxcel | matrix | 1.457 | 31.52 | 7076 | ok |
| unique | 16 | openpyxl | normal | 10.511 | 34.49 | 6054 | ok |
| unique | 16 | openpyxl | write_only | 7.974 | 34.29 | 6038 | ok |
| unique | 16 | ruxcel | chunks | 1.358 | 31.64 | 7076 | ok |
| mixed | 16 | ruxcel | matrix | 4.575 | 31.68 | 7139 | ok |
| mixed | 16 | openpyxl | normal | 8.794 | 34.32 | 6442 | ok |
| mixed | 16 | openpyxl | write_only | 8.477 | 34.12 | 6426 | ok |
| mixed | 16 | ruxcel | chunks | 5.715 | 31.66 | 7139 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o19-check-openpyxl --check
python benchmarks/run.py --summary w1-o19-check-openpyxl
```
