# W1 · p19-check-openpyxl · check

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.237 | 31.18 | 6031 | ok |
| numbers | 16 | openpyxl | normal | 6.835 | 34.26 | 5879 | ok |
| numbers | 16 | openpyxl | write_only | 7.729 | 34.15 | 5862 | ok |
| numbers | 16 | ruxcel | chunks | 1.215 | 31.14 | 6031 | ok |
| repeated | 16 | ruxcel | matrix | 1.466 | 31.70 | 6962 | ok |
| repeated | 16 | openpyxl | normal | 7.585 | 34.36 | 6089 | ok |
| repeated | 16 | openpyxl | write_only | 8.435 | 34.17 | 6075 | ok |
| repeated | 16 | ruxcel | chunks | 1.772 | 31.54 | 6962 | ok |
| unique | 16 | ruxcel | matrix | 1.713 | 31.64 | 7078 | ok |
| unique | 16 | openpyxl | normal | 9.204 | 34.37 | 6056 | ok |
| unique | 16 | openpyxl | write_only | 8.173 | 34.31 | 6040 | ok |
| unique | 16 | ruxcel | chunks | 1.452 | 31.50 | 7078 | ok |
| mixed | 16 | ruxcel | matrix | 6.578 | 31.92 | 7140 | ok |
| mixed | 16 | openpyxl | normal | 13.950 | 34.18 | 6444 | ok |
| mixed | 16 | openpyxl | write_only | 9.224 | 34.23 | 6428 | ok |
| mixed | 16 | ruxcel | chunks | 8.169 | 31.75 | 7140 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series p19-check-openpyxl --check
python benchmarks/run.py --summary p19-check-openpyxl
```
