# W1 · w1-validation-confirmed-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 3.762 | 31.96 | 6030 | ok |
| numbers | 16 | openpyxl | normal | 7.598 | 34.16 | 5879 | ok |
| numbers | 16 | openpyxl | write_only | 6.163 | 34.18 | 5862 | ok |
| numbers | 16 | ruxcel | chunks | 4.247 | 31.88 | 6030 | ok |
| repeated | 16 | ruxcel | matrix | 2.883 | 31.88 | 6961 | ok |
| repeated | 16 | openpyxl | normal | 9.271 | 34.44 | 6090 | ok |
| repeated | 16 | openpyxl | write_only | 9.662 | 34.31 | 6075 | ok |
| repeated | 16 | ruxcel | chunks | 3.837 | 31.88 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 3.146 | 31.80 | 7078 | ok |
| unique | 16 | openpyxl | normal | 11.472 | 34.30 | 6056 | ok |
| unique | 16 | openpyxl | write_only | 7.872 | 34.33 | 6040 | ok |
| unique | 16 | ruxcel | chunks | 3.258 | 31.88 | 7077 | ok |
| mixed | 16 | ruxcel | matrix | 6.368 | 32.43 | 7139 | ok |
| mixed | 16 | openpyxl | normal | 11.590 | 34.41 | 6444 | ok |
| mixed | 16 | openpyxl | write_only | 9.674 | 34.35 | 6428 | ok |
| mixed | 16 | ruxcel | chunks | 6.523 | 32.36 | 7139 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl --series w1-validation-confirmed-openpyxl --check
python benchmarks/run.py --summary w1-validation-confirmed-openpyxl
```
