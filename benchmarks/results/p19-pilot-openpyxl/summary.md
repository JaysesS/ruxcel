# W1 · p19-pilot-openpyxl · pilot

Ruxcel 0.1.0 и openpyxl 3.1.5, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
Временные файлы создаются в target/benchmark-cache. Время их использования входит в запись.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 460.345 | 85.19 | 573404 | ok |
| numbers | 10000 | openpyxl | normal | 1628.119 | 103.36 | 601336 | ok |
| numbers | 10000 | openpyxl | write_only | 1267.330 | 43.58 | 601315 | ok |
| numbers | 10000 | ruxcel | chunks | 428.570 | 69.66 | 573404 | ok |
| numbers | 100000 | ruxcel | matrix | 4987.772 | 771.71 | 5774662 | ok |
| numbers | 100000 | openpyxl | normal | 15210.500 | 713.63 | 5970138 | ok |
| numbers | 100000 | openpyxl | write_only | 11828.636 | 126.53 | 5970115 | ok |
| numbers | 100000 | ruxcel | chunks | 4515.487 | 603.24 | 5774662 | ok |
| repeated | 10000 | ruxcel | matrix | 441.484 | 85.36 | 640209 | ok |
| repeated | 10000 | openpyxl | normal | 1777.596 | 97.07 | 720099 | ok |
| repeated | 10000 | openpyxl | write_only | 1681.531 | 37.53 | 720074 | ok |
| repeated | 10000 | ruxcel | chunks | 446.213 | 67.09 | 640210 | ok |
| repeated | 100000 | ruxcel | matrix | 5446.715 | 772.34 | 6261471 | ok |
| repeated | 100000 | openpyxl | normal | 18846.541 | 652.51 | 7153770 | ok |
| repeated | 100000 | openpyxl | write_only | 15701.144 | 66.55 | 7153742 | ok |
| repeated | 100000 | ruxcel | chunks | 5372.458 | 598.81 | 6261470 | ok |
| unique | 10000 | ruxcel | matrix | 444.262 | 103.14 | 675145 | ok |
| unique | 10000 | openpyxl | normal | 1881.348 | 109.53 | 677769 | ok |
| unique | 10000 | openpyxl | write_only | 1715.810 | 50.03 | 677746 | ok |
| unique | 10000 | ruxcel | chunks | 427.985 | 89.09 | 675145 | ok |
| unique | 100000 | ruxcel | matrix | 5660.939 | 924.28 | 6681006 | ok |
| unique | 100000 | openpyxl | normal | 18950.010 | 774.58 | 6707713 | ok |
| unique | 100000 | openpyxl | write_only | 15293.503 | 188.60 | 6707684 | ok |
| unique | 100000 | ruxcel | chunks | 5562.309 | 770.75 | 6681007 | ok |
| mixed | 10000 | ruxcel | matrix | 825.878 | 107.11 | 788042 | ok |
| mixed | 10000 | openpyxl | normal | 1822.760 | 105.84 | 818336 | ok |
| mixed | 10000 | openpyxl | write_only | 1877.078 | 41.58 | 818312 | ok |
| mixed | 10000 | ruxcel | chunks | 800.887 | 94.07 | 788042 | ok |
| mixed | 100000 | ruxcel | matrix | 9014.079 | 955.84 | 7739712 | ok |
| mixed | 100000 | openpyxl | normal | 19008.013 | 738.47 | 8105686 | ok |
| mixed | 100000 | openpyxl | write_only | 18103.811 | 104.38 | 8105666 | ok |
| mixed | 100000 | ruxcel | chunks | 9457.223 | 800.66 | 7739712 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair openpyxl --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series p19-pilot-openpyxl --pilot
python benchmarks/run.py --summary p19-pilot-openpyxl
```
