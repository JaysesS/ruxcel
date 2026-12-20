# W1 · w1-xlsxwriter-pilot-v1 · pilot

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 1344.967 | 149.92 | 576674 | ok |
| numbers | 10000 | xlsxwriter | normal | 878.501 | 58.55 | 578701 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 881.073 | 36.36 | 574640 | ok |
| numbers | 10000 | ruxcel | chunks | 1385.732 | 150.07 | 576675 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 1003.503 | 75.05 | 578702 | ok |
| numbers | 100000 | ruxcel | matrix | 13953.358 | 1719.41 | 5807889 | ok |
| numbers | 100000 | xlsxwriter | normal | 8921.402 | 346.24 | 5818123 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 8422.799 | 119.30 | 5774902 | ok |
| numbers | 100000 | ruxcel | chunks | 26662.374 | 1719.01 | 5807889 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 9048.790 | 528.76 | 5818123 | ok |
| repeated | 10000 | ruxcel | matrix | 1412.609 | 178.38 | 640856 | ok |
| repeated | 10000 | xlsxwriter | normal | 909.181 | 52.53 | 654215 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 1121.961 | 30.33 | 720231 | ok |
| repeated | 10000 | ruxcel | chunks | 1370.239 | 178.59 | 640856 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 781.777 | 70.75 | 654215 | ok |
| repeated | 100000 | ruxcel | matrix | 14463.365 | 2001.79 | 6319201 | ok |
| repeated | 100000 | xlsxwriter | normal | 8773.930 | 285.48 | 6456594 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 10242.275 | 59.15 | 7153899 | ok |
| repeated | 100000 | ruxcel | chunks | 34558.326 | 1997.66 | 6319200 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 8423.234 | 480.11 | 6456594 | ok |
| unique | 10000 | ruxcel | matrix | 1477.775 | 208.79 | 1119855 | ok |
| unique | 10000 | xlsxwriter | normal | 1324.212 | 78.23 | 1130056 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1034.683 | 42.62 | 677901 | ok |
| unique | 10000 | ruxcel | chunks | 1613.743 | 208.65 | 1119854 | ok |
| unique | 10000 | xlsxwriter | in_memory | 1175.960 | 99.12 | 1130056 | ok |
| unique | 100000 | ruxcel | matrix | 16440.490 | 2329.95 | 11143700 | ok |
| unique | 100000 | xlsxwriter | normal | 13216.868 | 531.80 | 11247065 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 10047.229 | 181.49 | 6707846 | ok |
| unique | 100000 | ruxcel | chunks | 36880.744 | 2326.48 | 11143699 | ok |
| unique | 100000 | xlsxwriter | in_memory | 13281.601 | 787.39 | 11247065 | ok |
| mixed | 10000 | ruxcel | matrix | 1560.948 | 270.58 | 858512 | ok |
| mixed | 10000 | xlsxwriter | normal | 1058.501 | 58.32 | 873757 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 1326.985 | 34.53 | 793861 | ok |
| mixed | 10000 | ruxcel | chunks | 1781.242 | 270.82 | 858511 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 1028.201 | 77.76 | 873758 | ok |
| mixed | 100000 | ruxcel | matrix | 18143.357 | 2681.89 | 8505876 | ok |
| mixed | 100000 | xlsxwriter | normal | 10641.894 | 345.17 | 8671383 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 11006.838 | 96.91 | 7892403 | ok |
| mixed | 100000 | ruxcel | chunks | 51406.900 | 2745.78 | 8505876 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 11212.588 | 547.59 | 8671383 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --pair xlsxwriter --case W1 --pilot --series w1-xlsxwriter-pilot-v1 --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl
python benchmarks/run.py --summary w1-xlsxwriter-pilot-v1
```
