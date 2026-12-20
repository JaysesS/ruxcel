# W1 · w1-o19-pilot-openpyxl · pilot

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 345.315 | 43.12 | 573403 | ok |
| numbers | 10000 | openpyxl | normal | 1359.080 | 103.68 | 601335 | ok |
| numbers | 10000 | openpyxl | write_only | 1062.718 | 43.64 | 601313 | ok |
| numbers | 10000 | ruxcel | chunks | 321.607 | 43.27 | 573403 | ok |
| numbers | 100000 | ruxcel | matrix | 3047.201 | 151.78 | 5774661 | ok |
| numbers | 100000 | openpyxl | normal | 14915.746 | 713.75 | 5970138 | ok |
| numbers | 100000 | openpyxl | write_only | 10165.259 | 126.55 | 5970116 | ok |
| numbers | 100000 | ruxcel | chunks | 3358.153 | 153.00 | 5774662 | ok |
| repeated | 10000 | ruxcel | matrix | 363.572 | 36.20 | 640209 | ok |
| repeated | 10000 | openpyxl | normal | 1895.163 | 97.00 | 720100 | ok |
| repeated | 10000 | openpyxl | write_only | 1705.151 | 37.62 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 341.538 | 35.77 | 640209 | ok |
| repeated | 100000 | ruxcel | matrix | 3289.116 | 77.70 | 6261471 | ok |
| repeated | 100000 | openpyxl | normal | 19374.528 | 652.23 | 7153767 | ok |
| repeated | 100000 | openpyxl | write_only | 16033.468 | 66.51 | 7153743 | ok |
| repeated | 100000 | ruxcel | chunks | 3255.676 | 78.71 | 6261470 | ok |
| unique | 10000 | ruxcel | matrix | 320.855 | 51.65 | 675145 | ok |
| unique | 10000 | openpyxl | normal | 1746.859 | 109.34 | 677771 | ok |
| unique | 10000 | openpyxl | write_only | 1523.788 | 49.80 | 677746 | ok |
| unique | 10000 | ruxcel | chunks | 303.797 | 52.01 | 675145 | ok |
| unique | 100000 | ruxcel | matrix | 3149.231 | 236.75 | 6681005 | ok |
| unique | 100000 | openpyxl | normal | 19957.581 | 774.89 | 6707714 | ok |
| unique | 100000 | openpyxl | write_only | 15532.190 | 188.46 | 6707685 | ok |
| unique | 100000 | ruxcel | chunks | 3132.952 | 239.54 | 6681007 | ok |
| mixed | 10000 | ruxcel | matrix | 450.116 | 42.38 | 788041 | ok |
| mixed | 10000 | openpyxl | normal | 1969.930 | 105.97 | 818335 | ok |
| mixed | 10000 | openpyxl | write_only | 1887.887 | 41.51 | 818313 | ok |
| mixed | 10000 | ruxcel | chunks | 491.795 | 42.52 | 788041 | ok |
| mixed | 100000 | ruxcel | matrix | 4544.550 | 139.08 | 7739712 | ok |
| mixed | 100000 | openpyxl | normal | 20047.761 | 738.03 | 8105686 | ok |
| mixed | 100000 | openpyxl | write_only | 18270.700 | 104.07 | 8105667 | ok |
| mixed | 100000 | ruxcel | chunks | 4935.973 | 141.07 | 7739711 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o19-pilot-openpyxl --pilot
python benchmarks/run.py --summary w1-o19-pilot-openpyxl
```
