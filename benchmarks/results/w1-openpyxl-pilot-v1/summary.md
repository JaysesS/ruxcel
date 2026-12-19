# W1 · w1-openpyxl-pilot-v1 · pilot

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 1214.697 | 149.72 | 576675 | ok |
| numbers | 10000 | openpyxl | normal | 1338.596 | 102.80 | 601332 | ok |
| numbers | 10000 | openpyxl | write_only | 1118.860 | 43.00 | 601315 | ok |
| numbers | 10000 | ruxcel | chunks | 1279.540 | 149.91 | 576675 | ok |
| numbers | 100000 | ruxcel | matrix | 13640.697 | 1718.96 | 5807889 | ok |
| numbers | 100000 | openpyxl | normal | 15008.541 | 712.85 | 5970140 | ok |
| numbers | 100000 | openpyxl | write_only | 11810.260 | 125.85 | 5970116 | ok |
| numbers | 100000 | ruxcel | chunks | 26769.245 | 1718.75 | 5807888 | ok |
| repeated | 10000 | ruxcel | matrix | 1340.371 | 178.09 | 640856 | ok |
| repeated | 10000 | openpyxl | normal | 1928.504 | 96.66 | 720100 | ok |
| repeated | 10000 | openpyxl | write_only | 1723.149 | 37.13 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 1523.499 | 178.25 | 640856 | ok |
| repeated | 100000 | ruxcel | matrix | 14553.959 | 2000.68 | 6319200 | ok |
| repeated | 100000 | openpyxl | normal | 19594.365 | 651.73 | 7153768 | ok |
| repeated | 100000 | openpyxl | write_only | 16762.385 | 65.76 | 7153741 | ok |
| repeated | 100000 | ruxcel | chunks | 36691.568 | 1997.31 | 6319200 | ok |
| unique | 10000 | ruxcel | matrix | 1358.973 | 208.60 | 1119855 | ok |
| unique | 10000 | openpyxl | normal | 1724.905 | 108.83 | 677772 | ok |
| unique | 10000 | openpyxl | write_only | 1467.117 | 49.19 | 677746 | ok |
| unique | 10000 | ruxcel | chunks | 1664.762 | 208.29 | 1119854 | ok |
| unique | 100000 | ruxcel | matrix | 16976.794 | 2329.41 | 11143699 | ok |
| unique | 100000 | openpyxl | normal | 19094.900 | 774.07 | 6707714 | ok |
| unique | 100000 | openpyxl | write_only | 16383.529 | 187.99 | 6707686 | ok |
| unique | 100000 | ruxcel | chunks | 38944.177 | 2325.89 | 11143700 | ok |
| mixed | 10000 | ruxcel | matrix | 1742.143 | 270.62 | 858511 | ok |
| mixed | 10000 | openpyxl | normal | 1910.097 | 105.43 | 818332 | ok |
| mixed | 10000 | openpyxl | write_only | 1881.889 | 40.84 | 818312 | ok |
| mixed | 10000 | ruxcel | chunks | 1807.429 | 270.57 | 858512 | ok |
| mixed | 100000 | ruxcel | matrix | 19949.486 | 2746.15 | 8505875 | ok |
| mixed | 100000 | openpyxl | normal | 19453.612 | 737.59 | 8105687 | ok |
| mixed | 100000 | openpyxl | write_only | 18347.222 | 103.51 | 8105666 | ok |
| mixed | 100000 | ruxcel | chunks | 54556.001 | 2745.30 | 8505875 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --pair openpyxl --case W1 --pilot --series w1-openpyxl-pilot-v1 --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl
python benchmarks/run.py --summary w1-openpyxl-pilot-v1
```
