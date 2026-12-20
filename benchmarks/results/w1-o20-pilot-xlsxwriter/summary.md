# W1 · w1-o20-pilot-xlsxwriter · pilot

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 288.637 | 42.74 | 573404 | ok |
| numbers | 10000 | xlsxwriter | normal | 812.492 | 58.70 | 578700 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 809.215 | 36.60 | 574639 | ok |
| numbers | 10000 | ruxcel | chunks | 317.800 | 42.69 | 573403 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 804.557 | 75.20 | 578701 | ok |
| numbers | 100000 | ruxcel | matrix | 2985.586 | 146.52 | 5774661 | ok |
| numbers | 100000 | xlsxwriter | normal | 8142.766 | 346.48 | 5818122 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 7960.409 | 119.52 | 5774901 | ok |
| numbers | 100000 | ruxcel | chunks | 2925.583 | 147.29 | 5774661 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 8220.501 | 529.25 | 5818123 | ok |
| repeated | 10000 | ruxcel | matrix | 362.894 | 35.30 | 640210 | ok |
| repeated | 10000 | xlsxwriter | normal | 799.151 | 52.80 | 654214 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 1039.992 | 30.69 | 720230 | ok |
| repeated | 10000 | ruxcel | chunks | 303.152 | 35.27 | 640209 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 853.167 | 70.96 | 654214 | ok |
| repeated | 100000 | ruxcel | matrix | 3039.532 | 71.64 | 6261471 | ok |
| repeated | 100000 | xlsxwriter | normal | 8321.227 | 285.81 | 6456593 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 10137.241 | 59.63 | 7153898 | ok |
| repeated | 100000 | ruxcel | chunks | 3018.177 | 72.35 | 6261470 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 8666.000 | 480.39 | 6456594 | ok |
| unique | 10000 | ruxcel | matrix | 232.062 | 50.46 | 675145 | ok |
| unique | 10000 | xlsxwriter | normal | 1217.319 | 78.41 | 1130055 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1050.012 | 42.92 | 677900 | ok |
| unique | 10000 | ruxcel | chunks | 220.269 | 50.49 | 675145 | ok |
| unique | 10000 | xlsxwriter | in_memory | 1291.910 | 98.98 | 1130055 | ok |
| unique | 100000 | ruxcel | matrix | 2183.142 | 224.38 | 6681007 | ok |
| unique | 100000 | xlsxwriter | normal | 12496.383 | 531.96 | 11247064 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 10050.690 | 181.80 | 6707846 | ok |
| unique | 100000 | ruxcel | chunks | 2439.522 | 227.45 | 6681006 | ok |
| unique | 100000 | xlsxwriter | in_memory | 12820.864 | 787.51 | 11247064 | ok |
| mixed | 10000 | ruxcel | matrix | 304.917 | 40.93 | 788041 | ok |
| mixed | 10000 | xlsxwriter | normal | 1056.378 | 58.65 | 873757 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 1061.917 | 34.80 | 793860 | ok |
| mixed | 10000 | ruxcel | chunks | 275.617 | 40.77 | 788041 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 998.240 | 77.90 | 873757 | ok |
| mixed | 100000 | ruxcel | matrix | 2707.727 | 128.90 | 7739711 | ok |
| mixed | 100000 | xlsxwriter | normal | 10840.008 | 345.80 | 8671382 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 10573.696 | 97.15 | 7892403 | ok |
| mixed | 100000 | ruxcel | chunks | 2793.201 | 129.60 | 7739712 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 10137.592 | 547.86 | 8671383 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-pilot-xlsxwriter --pilot
python benchmarks/run.py --summary w1-o20-pilot-xlsxwriter
```
