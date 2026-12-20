# W1 · w1-o20-pilot-openpyxl · pilot

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 289.910 | 42.76 | 573403 | ok |
| numbers | 10000 | openpyxl | normal | 1228.908 | 103.18 | 601331 | ok |
| numbers | 10000 | openpyxl | write_only | 984.576 | 43.46 | 601314 | ok |
| numbers | 10000 | ruxcel | chunks | 312.129 | 42.71 | 573403 | ok |
| numbers | 100000 | ruxcel | matrix | 2782.350 | 146.05 | 5774661 | ok |
| numbers | 100000 | openpyxl | normal | 13920.936 | 713.53 | 5970138 | ok |
| numbers | 100000 | openpyxl | write_only | 10155.672 | 126.50 | 5970116 | ok |
| numbers | 100000 | ruxcel | chunks | 2918.848 | 148.04 | 5774662 | ok |
| repeated | 10000 | ruxcel | matrix | 338.744 | 35.41 | 640209 | ok |
| repeated | 10000 | openpyxl | normal | 1716.570 | 97.15 | 720099 | ok |
| repeated | 10000 | openpyxl | write_only | 1514.882 | 37.61 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 332.017 | 35.27 | 640208 | ok |
| repeated | 100000 | ruxcel | matrix | 3023.759 | 71.61 | 6261470 | ok |
| repeated | 100000 | openpyxl | normal | 19070.432 | 652.51 | 7153767 | ok |
| repeated | 100000 | openpyxl | write_only | 14518.293 | 66.52 | 7153742 | ok |
| repeated | 100000 | ruxcel | chunks | 2973.813 | 72.32 | 6261471 | ok |
| unique | 10000 | ruxcel | matrix | 220.188 | 50.56 | 675144 | ok |
| unique | 10000 | openpyxl | normal | 1669.252 | 109.48 | 677767 | ok |
| unique | 10000 | openpyxl | write_only | 1604.009 | 49.90 | 677745 | ok |
| unique | 10000 | ruxcel | chunks | 215.939 | 50.84 | 675143 | ok |
| unique | 100000 | ruxcel | matrix | 2246.503 | 224.35 | 6681006 | ok |
| unique | 100000 | openpyxl | normal | 18373.549 | 774.75 | 6707714 | ok |
| unique | 100000 | openpyxl | write_only | 14599.356 | 188.71 | 6707685 | ok |
| unique | 100000 | ruxcel | chunks | 2293.693 | 227.08 | 6681006 | ok |
| mixed | 10000 | ruxcel | matrix | 274.036 | 41.19 | 788041 | ok |
| mixed | 10000 | openpyxl | normal | 1746.607 | 105.94 | 818335 | ok |
| mixed | 10000 | openpyxl | write_only | 1803.824 | 41.60 | 818314 | ok |
| mixed | 10000 | ruxcel | chunks | 274.870 | 40.98 | 788041 | ok |
| mixed | 100000 | ruxcel | matrix | 3013.571 | 128.82 | 7739711 | ok |
| mixed | 100000 | openpyxl | normal | 18555.879 | 737.97 | 8105687 | ok |
| mixed | 100000 | openpyxl | write_only | 18496.355 | 104.22 | 8105666 | ok |
| mixed | 100000 | ruxcel | chunks | 2728.810 | 129.80 | 7739712 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-pilot-openpyxl --pilot
python benchmarks/run.py --summary w1-o20-pilot-openpyxl
```
