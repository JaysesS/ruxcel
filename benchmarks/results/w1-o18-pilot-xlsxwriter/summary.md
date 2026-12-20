# W1 · w1-o18-pilot-xlsxwriter · pilot

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 290.214 | 43.41 | 573403 | ok |
| numbers | 10000 | xlsxwriter | normal | 851.892 | 58.80 | 578700 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 809.169 | 36.62 | 574639 | ok |
| numbers | 10000 | ruxcel | chunks | 301.251 | 43.38 | 573403 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 790.314 | 75.10 | 578701 | ok |
| numbers | 100000 | ruxcel | matrix | 3082.995 | 154.40 | 5774661 | ok |
| numbers | 100000 | xlsxwriter | normal | 8480.395 | 346.60 | 5818123 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 7910.559 | 119.59 | 5774902 | ok |
| numbers | 100000 | ruxcel | chunks | 2853.565 | 154.96 | 5774661 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 7925.177 | 528.95 | 5818123 | ok |
| repeated | 10000 | ruxcel | matrix | 311.189 | 41.16 | 640210 | ok |
| repeated | 10000 | xlsxwriter | normal | 776.382 | 52.64 | 654215 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 997.200 | 30.68 | 720231 | ok |
| repeated | 10000 | ruxcel | chunks | 315.139 | 41.32 | 640209 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 813.780 | 70.99 | 654215 | ok |
| repeated | 100000 | ruxcel | matrix | 3134.052 | 131.32 | 6261470 | ok |
| repeated | 100000 | xlsxwriter | normal | 8140.946 | 285.61 | 6456594 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 9903.967 | 59.64 | 7153899 | ok |
| repeated | 100000 | ruxcel | chunks | 3067.708 | 132.22 | 6261471 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 8034.917 | 480.11 | 6456594 | ok |
| unique | 10000 | ruxcel | matrix | 309.055 | 53.46 | 675145 | ok |
| unique | 10000 | xlsxwriter | normal | 1285.182 | 78.46 | 1130056 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1002.258 | 42.91 | 677900 | ok |
| unique | 10000 | ruxcel | chunks | 288.212 | 53.64 | 675145 | ok |
| unique | 10000 | xlsxwriter | in_memory | 1173.663 | 99.22 | 1130056 | ok |
| unique | 100000 | ruxcel | matrix | 2955.422 | 254.84 | 6681007 | ok |
| unique | 100000 | xlsxwriter | normal | 13227.623 | 531.86 | 11247065 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 10432.649 | 181.60 | 6707846 | ok |
| unique | 100000 | ruxcel | chunks | 3151.909 | 255.63 | 6681006 | ok |
| unique | 100000 | xlsxwriter | in_memory | 12622.047 | 787.39 | 11247064 | ok |
| mixed | 10000 | ruxcel | matrix | 427.177 | 42.33 | 788041 | ok |
| mixed | 10000 | xlsxwriter | normal | 968.942 | 58.71 | 873756 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 1063.923 | 34.75 | 793861 | ok |
| mixed | 10000 | ruxcel | chunks | 426.127 | 43.05 | 788041 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 951.252 | 77.88 | 873757 | ok |
| mixed | 100000 | ruxcel | matrix | 4266.799 | 144.25 | 7739712 | ok |
| mixed | 100000 | xlsxwriter | normal | 9968.363 | 345.51 | 8671383 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 10987.587 | 97.21 | 7892403 | ok |
| mixed | 100000 | ruxcel | chunks | 4313.208 | 145.00 | 7739712 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 10510.450 | 547.82 | 8671383 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o18-pilot-xlsxwriter --pilot
python benchmarks/run.py --summary w1-o18-pilot-xlsxwriter
```
