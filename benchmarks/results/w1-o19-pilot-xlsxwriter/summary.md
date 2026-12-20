# W1 · w1-o19-pilot-xlsxwriter · pilot

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 305.809 | 43.48 | 573403 | ok |
| numbers | 10000 | xlsxwriter | normal | 836.027 | 58.61 | 578700 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 841.180 | 36.78 | 574638 | ok |
| numbers | 10000 | ruxcel | chunks | 338.529 | 43.34 | 573403 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 908.622 | 75.31 | 578700 | ok |
| numbers | 100000 | ruxcel | matrix | 3271.894 | 151.98 | 5774660 | ok |
| numbers | 100000 | xlsxwriter | normal | 9168.503 | 346.59 | 5818122 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 8038.439 | 119.47 | 5774901 | ok |
| numbers | 100000 | ruxcel | chunks | 3086.955 | 152.69 | 5774661 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 8658.422 | 529.04 | 5818122 | ok |
| repeated | 10000 | ruxcel | matrix | 344.592 | 36.22 | 640208 | ok |
| repeated | 10000 | xlsxwriter | normal | 795.527 | 52.64 | 654214 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 1043.361 | 30.62 | 720231 | ok |
| repeated | 10000 | ruxcel | chunks | 322.446 | 35.74 | 640210 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 789.676 | 70.88 | 654214 | ok |
| repeated | 100000 | ruxcel | matrix | 3501.734 | 78.06 | 6261470 | ok |
| repeated | 100000 | xlsxwriter | normal | 9035.323 | 285.79 | 6456593 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 11165.624 | 59.67 | 7153898 | ok |
| repeated | 100000 | ruxcel | chunks | 3139.173 | 78.84 | 6261470 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 8214.000 | 480.49 | 6456593 | ok |
| unique | 10000 | ruxcel | matrix | 311.233 | 51.80 | 675145 | ok |
| unique | 10000 | xlsxwriter | normal | 1362.347 | 78.60 | 1130056 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1107.436 | 42.88 | 677901 | ok |
| unique | 10000 | ruxcel | chunks | 298.371 | 52.06 | 675145 | ok |
| unique | 10000 | xlsxwriter | in_memory | 1212.484 | 99.25 | 1130056 | ok |
| unique | 100000 | ruxcel | matrix | 2960.069 | 236.94 | 6681007 | ok |
| unique | 100000 | xlsxwriter | normal | 12460.182 | 532.11 | 11247064 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 9863.515 | 181.78 | 6707846 | ok |
| unique | 100000 | ruxcel | chunks | 3026.911 | 239.87 | 6681006 | ok |
| unique | 100000 | xlsxwriter | in_memory | 12449.356 | 787.65 | 11247063 | ok |
| mixed | 10000 | ruxcel | matrix | 425.514 | 42.26 | 788041 | ok |
| mixed | 10000 | xlsxwriter | normal | 970.417 | 58.68 | 873756 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 1097.093 | 34.65 | 793860 | ok |
| mixed | 10000 | ruxcel | chunks | 434.564 | 42.71 | 788041 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 949.002 | 77.68 | 873756 | ok |
| mixed | 100000 | ruxcel | matrix | 4512.577 | 139.09 | 7739711 | ok |
| mixed | 100000 | xlsxwriter | normal | 11059.826 | 345.50 | 8671381 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 10699.185 | 97.24 | 7892402 | ok |
| mixed | 100000 | ruxcel | chunks | 4749.969 | 140.86 | 7739711 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 9905.087 | 548.06 | 8671383 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o19-pilot-xlsxwriter --pilot
python benchmarks/run.py --summary w1-o19-pilot-xlsxwriter
```
