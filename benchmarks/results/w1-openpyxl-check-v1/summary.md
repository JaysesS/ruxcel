# W1 · w1-openpyxl-check-v1 · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 2.627 | 31.31 | 6030 | ok |
| numbers | 16 | openpyxl | normal | 7.075 | 35.88 | 5878 | ok |
| numbers | 16 | openpyxl | write_only | 8.191 | 33.61 | 5862 | ok |
| numbers | 16 | ruxcel | chunks | 3.217 | 31.17 | 6031 | ok |
| repeated | 16 | ruxcel | matrix | 2.702 | 31.30 | 6962 | ok |
| repeated | 16 | openpyxl | normal | 11.291 | 33.60 | 6089 | ok |
| repeated | 16 | openpyxl | write_only | 9.433 | 33.49 | 6074 | ok |
| repeated | 16 | ruxcel | chunks | 3.164 | 31.36 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 3.049 | 31.11 | 7078 | ok |
| unique | 16 | openpyxl | normal | 8.981 | 33.45 | 6055 | ok |
| unique | 16 | openpyxl | write_only | 9.877 | 33.44 | 6039 | ok |
| unique | 16 | ruxcel | chunks | 3.352 | 31.19 | 7078 | ok |
| mixed | 16 | ruxcel | matrix | 10.405 | 31.60 | 7139 | ok |
| mixed | 16 | openpyxl | normal | 9.387 | 33.63 | 6443 | ok |
| mixed | 16 | openpyxl | write_only | 10.161 | 33.36 | 6427 | ok |
| mixed | 16 | ruxcel | chunks | 5.674 | 31.63 | 7139 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --pair openpyxl --case W1 --check --series w1-openpyxl-check-v1 --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl
python benchmarks/run.py --summary w1-openpyxl-check-v1
```
