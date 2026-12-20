# W1 · w1-o20-repeat-check-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.070 | 30.97 | 6030 | ok |
| numbers | 16 | openpyxl | normal | 7.964 | 34.25 | 5879 | ok |
| numbers | 16 | openpyxl | write_only | 8.013 | 34.27 | 5862 | ok |
| numbers | 16 | ruxcel | chunks | 1.139 | 31.11 | 6030 | ok |
| repeated | 16 | ruxcel | matrix | 1.389 | 31.12 | 6962 | ok |
| repeated | 16 | openpyxl | normal | 11.309 | 34.33 | 6089 | ok |
| repeated | 16 | openpyxl | write_only | 11.680 | 34.11 | 6074 | ok |
| repeated | 16 | ruxcel | chunks | 1.474 | 31.22 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 1.545 | 31.07 | 7078 | ok |
| unique | 16 | openpyxl | normal | 6.831 | 34.39 | 6055 | ok |
| unique | 16 | openpyxl | write_only | 8.891 | 34.29 | 6039 | ok |
| unique | 16 | ruxcel | chunks | 1.387 | 31.10 | 7078 | ok |
| mixed | 16 | ruxcel | matrix | 4.204 | 31.30 | 7140 | ok |
| mixed | 16 | openpyxl | normal | 7.779 | 34.41 | 6443 | ok |
| mixed | 16 | openpyxl | write_only | 8.859 | 34.39 | 6427 | ok |
| mixed | 16 | ruxcel | chunks | 2.623 | 31.16 | 7140 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-repeat-check-openpyxl --check
python benchmarks/run.py --summary w1-o20-repeat-check-openpyxl
```
