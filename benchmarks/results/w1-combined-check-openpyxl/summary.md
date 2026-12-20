# W1 · w1-combined-check-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 3.866 | 31.89 | 6031 | ok |
| numbers | 16 | openpyxl | normal | 9.778 | 34.18 | 5878 | ok |
| numbers | 16 | openpyxl | write_only | 7.621 | 34.15 | 5861 | ok |
| numbers | 16 | ruxcel | chunks | 4.209 | 31.79 | 6030 | ok |
| repeated | 16 | ruxcel | matrix | 2.891 | 31.91 | 6961 | ok |
| repeated | 16 | openpyxl | normal | 11.624 | 34.25 | 6088 | ok |
| repeated | 16 | openpyxl | write_only | 8.581 | 34.07 | 6074 | ok |
| repeated | 16 | ruxcel | chunks | 3.571 | 31.83 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 2.976 | 31.89 | 7078 | ok |
| unique | 16 | openpyxl | normal | 9.328 | 34.21 | 6055 | ok |
| unique | 16 | openpyxl | write_only | 7.491 | 34.21 | 6039 | ok |
| unique | 16 | ruxcel | chunks | 2.758 | 32.06 | 7078 | ok |
| mixed | 16 | ruxcel | matrix | 6.127 | 32.25 | 7140 | ok |
| mixed | 16 | openpyxl | normal | 7.889 | 34.27 | 6443 | ok |
| mixed | 16 | openpyxl | write_only | 7.373 | 34.10 | 6427 | ok |
| mixed | 16 | ruxcel | chunks | 5.618 | 32.23 | 7140 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl --series w1-combined-check-openpyxl --check
python benchmarks/run.py --summary w1-combined-check-openpyxl
```
