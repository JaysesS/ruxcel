# W1 · w1-o20-check-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.081 | 31.18 | 6030 | ok |
| numbers | 16 | openpyxl | normal | 6.366 | 34.32 | 5878 | ok |
| numbers | 16 | openpyxl | write_only | 9.384 | 34.32 | 5861 | ok |
| numbers | 16 | ruxcel | chunks | 1.017 | 30.94 | 6030 | ok |
| repeated | 16 | ruxcel | matrix | 1.348 | 31.19 | 6961 | ok |
| repeated | 16 | openpyxl | normal | 10.177 | 34.23 | 6088 | ok |
| repeated | 16 | openpyxl | write_only | 8.888 | 34.21 | 6073 | ok |
| repeated | 16 | ruxcel | chunks | 1.524 | 31.15 | 6961 | ok |
| unique | 16 | ruxcel | matrix | 1.883 | 31.18 | 7077 | ok |
| unique | 16 | openpyxl | normal | 9.401 | 34.41 | 6054 | ok |
| unique | 16 | openpyxl | write_only | 7.675 | 34.32 | 6038 | ok |
| unique | 16 | ruxcel | chunks | 1.484 | 31.25 | 7076 | ok |
| mixed | 16 | ruxcel | matrix | 2.942 | 31.25 | 7138 | ok |
| mixed | 16 | openpyxl | normal | 7.110 | 34.31 | 6442 | ok |
| mixed | 16 | openpyxl | write_only | 7.213 | 34.28 | 6426 | ok |
| mixed | 16 | ruxcel | chunks | 2.337 | 31.19 | 7139 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-check-openpyxl --check
python benchmarks/run.py --summary w1-o20-check-openpyxl
```
