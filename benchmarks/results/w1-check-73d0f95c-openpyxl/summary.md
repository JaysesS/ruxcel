# W1 · w1-check-73d0f95c-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.177 | 31.59 | 6031 | ok |
| numbers | 16 | openpyxl | normal | 10.255 | 34.21 | 5880 | ok |
| numbers | 16 | openpyxl | write_only | 10.379 | 34.32 | 5863 | ok |
| numbers | 16 | ruxcel | chunks | 1.147 | 31.52 | 6031 | ok |
| repeated | 16 | ruxcel | matrix | 1.542 | 31.69 | 6962 | ok |
| repeated | 16 | openpyxl | normal | 11.075 | 34.40 | 6090 | ok |
| repeated | 16 | openpyxl | write_only | 15.276 | 34.18 | 6075 | ok |
| repeated | 16 | ruxcel | chunks | 1.426 | 31.91 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 1.361 | 31.82 | 7078 | ok |
| unique | 16 | openpyxl | normal | 8.588 | 34.36 | 6056 | ok |
| unique | 16 | openpyxl | write_only | 7.789 | 34.30 | 6040 | ok |
| unique | 16 | ruxcel | chunks | 1.395 | 31.79 | 7078 | ok |
| mixed | 16 | ruxcel | matrix | 6.439 | 32.03 | 7140 | ok |
| mixed | 16 | openpyxl | normal | 16.048 | 34.38 | 6444 | ok |
| mixed | 16 | openpyxl | write_only | 8.881 | 34.19 | 6428 | ok |
| mixed | 16 | ruxcel | chunks | 5.557 | 32.05 | 7140 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/opt/final/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-check-73d0f95c-openpyxl --check
python benchmarks/run.py --summary w1-check-73d0f95c-openpyxl
```
