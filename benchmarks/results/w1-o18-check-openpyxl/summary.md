# W1 · w1-o18-check-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.666 | 31.03 | 6031 | ok |
| numbers | 16 | openpyxl | normal | 9.444 | 34.22 | 5880 | ok |
| numbers | 16 | openpyxl | write_only | 6.571 | 34.20 | 5863 | ok |
| numbers | 16 | ruxcel | chunks | 0.903 | 31.07 | 6031 | ok |
| repeated | 16 | ruxcel | matrix | 1.495 | 31.45 | 6962 | ok |
| repeated | 16 | openpyxl | normal | 10.722 | 34.29 | 6090 | ok |
| repeated | 16 | openpyxl | write_only | 6.235 | 34.32 | 6075 | ok |
| repeated | 16 | ruxcel | chunks | 1.143 | 31.58 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 1.262 | 31.42 | 7078 | ok |
| unique | 16 | openpyxl | normal | 10.602 | 34.38 | 6056 | ok |
| unique | 16 | openpyxl | write_only | 6.290 | 34.19 | 6040 | ok |
| unique | 16 | ruxcel | chunks | 1.179 | 31.67 | 7078 | ok |
| mixed | 16 | ruxcel | matrix | 4.103 | 31.76 | 7140 | ok |
| mixed | 16 | openpyxl | normal | 7.067 | 34.35 | 6444 | ok |
| mixed | 16 | openpyxl | write_only | 7.825 | 34.07 | 6428 | ok |
| mixed | 16 | ruxcel | chunks | 4.341 | 31.98 | 7140 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o18-check-openpyxl --check
python benchmarks/run.py --summary w1-o18-check-openpyxl
```
