# W1 · w1-pilot-73d0f95c-xlsxwriter · pilot

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 407.903 | 89.27 | 576675 | ok |
| numbers | 10000 | xlsxwriter | normal | 821.123 | 58.75 | 578701 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 809.517 | 36.75 | 574640 | ok |
| numbers | 10000 | ruxcel | chunks | 407.461 | 89.44 | 576675 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 863.886 | 75.33 | 578701 | ok |
| numbers | 100000 | ruxcel | matrix | 4911.179 | 772.38 | 5807889 | ok |
| numbers | 100000 | xlsxwriter | normal | 9163.975 | 346.52 | 5818123 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 8260.202 | 119.49 | 5774902 | ok |
| numbers | 100000 | ruxcel | chunks | 5131.739 | 747.26 | 5807890 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 8274.171 | 528.96 | 5818123 | ok |
| repeated | 10000 | ruxcel | matrix | 556.866 | 100.32 | 640856 | ok |
| repeated | 10000 | xlsxwriter | normal | 818.109 | 52.66 | 654215 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 1040.135 | 30.61 | 720232 | ok |
| repeated | 10000 | ruxcel | chunks | 574.037 | 99.36 | 640856 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 787.044 | 70.98 | 654215 | ok |
| repeated | 100000 | ruxcel | matrix | 6919.447 | 848.04 | 6319201 | ok |
| repeated | 100000 | xlsxwriter | normal | 8221.920 | 285.82 | 6456594 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 10211.171 | 59.35 | 7153900 | ok |
| repeated | 100000 | ruxcel | chunks | 6938.285 | 843.70 | 6319201 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 8011.281 | 480.11 | 6456593 | ok |
| unique | 10000 | ruxcel | matrix | 699.913 | 130.01 | 1119855 | ok |
| unique | 10000 | xlsxwriter | normal | 1213.524 | 78.54 | 1130056 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1126.474 | 42.97 | 677901 | ok |
| unique | 10000 | ruxcel | chunks | 670.781 | 129.52 | 1119855 | ok |
| unique | 10000 | xlsxwriter | in_memory | 1347.169 | 99.25 | 1130056 | ok |
| unique | 100000 | ruxcel | matrix | 9254.345 | 1176.28 | 11143700 | ok |
| unique | 100000 | xlsxwriter | normal | 12996.330 | 531.92 | 11247065 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 10422.954 | 181.52 | 6707846 | ok |
| unique | 100000 | ruxcel | chunks | 9630.397 | 1172.02 | 11143700 | ok |
| unique | 100000 | xlsxwriter | in_memory | 12730.939 | 787.77 | 11247065 | ok |
| mixed | 10000 | ruxcel | matrix | 1196.916 | 152.36 | 858512 | ok |
| mixed | 10000 | xlsxwriter | normal | 1092.148 | 58.66 | 873757 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 1083.333 | 34.48 | 793860 | ok |
| mixed | 10000 | ruxcel | chunks | 1225.823 | 152.23 | 858511 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 967.625 | 77.74 | 873757 | ok |
| mixed | 100000 | ruxcel | matrix | 14278.176 | 1285.96 | 8505876 | ok |
| mixed | 100000 | xlsxwriter | normal | 11179.143 | 345.65 | 8671383 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 11028.844 | 97.15 | 7892404 | ok |
| mixed | 100000 | ruxcel | chunks | 14252.022 | 1286.52 | 8505876 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 11247.065 | 547.77 | 8671383 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/opt/final/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-pilot-73d0f95c-xlsxwriter --pilot
python benchmarks/run.py --summary w1-pilot-73d0f95c-xlsxwriter
```
