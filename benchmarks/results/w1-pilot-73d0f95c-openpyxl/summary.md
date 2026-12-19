# W1 · w1-pilot-73d0f95c-openpyxl · pilot

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 435.382 | 89.14 | 576675 | ok |
| numbers | 10000 | openpyxl | normal | 1319.078 | 103.28 | 601336 | ok |
| numbers | 10000 | openpyxl | write_only | 980.904 | 43.71 | 601315 | ok |
| numbers | 10000 | ruxcel | chunks | 394.309 | 89.27 | 576675 | ok |
| numbers | 100000 | ruxcel | matrix | 4875.237 | 772.18 | 5807889 | ok |
| numbers | 100000 | openpyxl | normal | 14733.706 | 713.66 | 5970138 | ok |
| numbers | 100000 | openpyxl | write_only | 10229.712 | 126.48 | 5970117 | ok |
| numbers | 100000 | ruxcel | chunks | 5050.598 | 747.10 | 5807889 | ok |
| repeated | 10000 | ruxcel | matrix | 538.099 | 100.46 | 640856 | ok |
| repeated | 10000 | openpyxl | normal | 1734.764 | 97.10 | 720097 | ok |
| repeated | 10000 | openpyxl | write_only | 1466.757 | 37.73 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 541.487 | 99.33 | 640856 | ok |
| repeated | 100000 | ruxcel | matrix | 6920.609 | 848.09 | 6319201 | ok |
| repeated | 100000 | openpyxl | normal | 18137.268 | 651.90 | 7153768 | ok |
| repeated | 100000 | openpyxl | write_only | 15557.694 | 66.50 | 7153743 | ok |
| repeated | 100000 | ruxcel | chunks | 6834.510 | 843.95 | 6319201 | ok |
| unique | 10000 | ruxcel | matrix | 684.464 | 130.05 | 1119855 | ok |
| unique | 10000 | openpyxl | normal | 1838.721 | 109.56 | 677768 | ok |
| unique | 10000 | openpyxl | write_only | 1667.962 | 49.89 | 677746 | ok |
| unique | 10000 | ruxcel | chunks | 671.281 | 129.48 | 1119855 | ok |
| unique | 100000 | ruxcel | matrix | 9742.045 | 1176.41 | 11143700 | ok |
| unique | 100000 | openpyxl | normal | 18789.926 | 774.64 | 6707714 | ok |
| unique | 100000 | openpyxl | write_only | 14501.681 | 188.52 | 6707685 | ok |
| unique | 100000 | ruxcel | chunks | 9628.930 | 1172.05 | 11143700 | ok |
| mixed | 10000 | ruxcel | matrix | 1240.586 | 152.20 | 858512 | ok |
| mixed | 10000 | openpyxl | normal | 1865.299 | 106.04 | 818332 | ok |
| mixed | 10000 | openpyxl | write_only | 1759.410 | 41.47 | 818313 | ok |
| mixed | 10000 | ruxcel | chunks | 1281.891 | 152.31 | 858512 | ok |
| mixed | 100000 | ruxcel | matrix | 14711.976 | 1286.45 | 8505876 | ok |
| mixed | 100000 | openpyxl | normal | 19150.390 | 737.90 | 8105687 | ok |
| mixed | 100000 | openpyxl | write_only | 17553.070 | 104.07 | 8105667 | ok |
| mixed | 100000 | ruxcel | chunks | 13848.027 | 1222.51 | 8505876 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/opt/final/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-pilot-73d0f95c-openpyxl --pilot
python benchmarks/run.py --summary w1-pilot-73d0f95c-openpyxl
```
