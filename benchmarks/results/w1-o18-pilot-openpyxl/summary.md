# W1 · w1-o18-pilot-openpyxl · pilot

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 300.475 | 43.39 | 573405 | ok |
| numbers | 10000 | openpyxl | normal | 1186.836 | 103.50 | 601337 | ok |
| numbers | 10000 | openpyxl | write_only | 950.373 | 43.51 | 601316 | ok |
| numbers | 10000 | ruxcel | chunks | 288.668 | 43.27 | 573404 | ok |
| numbers | 100000 | ruxcel | matrix | 3067.877 | 154.80 | 5774663 | ok |
| numbers | 100000 | openpyxl | normal | 13114.201 | 713.63 | 5970138 | ok |
| numbers | 100000 | openpyxl | write_only | 10109.126 | 126.48 | 5970117 | ok |
| numbers | 100000 | ruxcel | chunks | 2877.131 | 154.56 | 5774663 | ok |
| repeated | 10000 | ruxcel | matrix | 351.679 | 41.00 | 640210 | ok |
| repeated | 10000 | openpyxl | normal | 1685.692 | 97.29 | 720096 | ok |
| repeated | 10000 | openpyxl | write_only | 1418.182 | 37.68 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 310.758 | 41.04 | 640210 | ok |
| repeated | 100000 | ruxcel | matrix | 3069.993 | 131.37 | 6261471 | ok |
| repeated | 100000 | openpyxl | normal | 18631.600 | 652.22 | 7153767 | ok |
| repeated | 100000 | openpyxl | write_only | 14212.791 | 66.47 | 7153743 | ok |
| repeated | 100000 | ruxcel | chunks | 3101.030 | 132.27 | 6261471 | ok |
| unique | 10000 | ruxcel | matrix | 289.129 | 53.36 | 675146 | ok |
| unique | 10000 | openpyxl | normal | 1624.551 | 109.45 | 677769 | ok |
| unique | 10000 | openpyxl | write_only | 1434.089 | 49.83 | 677746 | ok |
| unique | 10000 | ruxcel | chunks | 297.670 | 53.70 | 675146 | ok |
| unique | 100000 | ruxcel | matrix | 2818.819 | 254.48 | 6681008 | ok |
| unique | 100000 | openpyxl | normal | 18490.870 | 774.70 | 6707714 | ok |
| unique | 100000 | openpyxl | write_only | 14228.419 | 188.80 | 6707689 | ok |
| unique | 100000 | ruxcel | chunks | 2977.558 | 255.83 | 6681006 | ok |
| mixed | 10000 | ruxcel | matrix | 452.140 | 42.51 | 788042 | ok |
| mixed | 10000 | openpyxl | normal | 1824.857 | 105.97 | 818332 | ok |
| mixed | 10000 | openpyxl | write_only | 1698.322 | 41.49 | 818312 | ok |
| mixed | 10000 | ruxcel | chunks | 441.486 | 42.67 | 788041 | ok |
| mixed | 100000 | ruxcel | matrix | 4327.779 | 144.11 | 7739712 | ok |
| mixed | 100000 | openpyxl | normal | 19725.879 | 738.18 | 8105688 | ok |
| mixed | 100000 | openpyxl | write_only | 18151.501 | 104.26 | 8105666 | ok |
| mixed | 100000 | ruxcel | chunks | 4220.820 | 144.92 | 7739711 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o18-pilot-openpyxl --pilot
python benchmarks/run.py --summary w1-o18-pilot-openpyxl
```
