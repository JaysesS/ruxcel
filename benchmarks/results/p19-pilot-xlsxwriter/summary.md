# W1 · p19-pilot-xlsxwriter · pilot

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 10000 | ruxcel | matrix | 385.813 | 85.21 | 573404 | ok |
| numbers | 10000 | xlsxwriter | normal | 817.660 | 58.66 | 578701 | ok |
| numbers | 10000 | xlsxwriter | constant_memory | 848.376 | 36.83 | 574640 | ok |
| numbers | 10000 | ruxcel | chunks | 389.908 | 69.77 | 573404 | ok |
| numbers | 10000 | xlsxwriter | in_memory | 826.896 | 75.45 | 578701 | ok |
| numbers | 100000 | ruxcel | matrix | 4507.399 | 771.61 | 5774662 | ok |
| numbers | 100000 | xlsxwriter | normal | 8699.130 | 346.49 | 5818123 | ok |
| numbers | 100000 | xlsxwriter | constant_memory | 8289.786 | 119.50 | 5774902 | ok |
| numbers | 100000 | ruxcel | chunks | 4505.011 | 603.05 | 5774662 | ok |
| numbers | 100000 | xlsxwriter | in_memory | 8672.843 | 528.95 | 5818122 | ok |
| repeated | 10000 | ruxcel | matrix | 480.424 | 85.29 | 640210 | ok |
| repeated | 10000 | xlsxwriter | normal | 822.354 | 52.86 | 654215 | ok |
| repeated | 10000 | xlsxwriter | constant_memory | 1068.793 | 30.77 | 720231 | ok |
| repeated | 10000 | ruxcel | chunks | 451.693 | 67.15 | 640210 | ok |
| repeated | 10000 | xlsxwriter | in_memory | 784.901 | 71.04 | 654215 | ok |
| repeated | 100000 | ruxcel | matrix | 5286.716 | 772.30 | 6261471 | ok |
| repeated | 100000 | xlsxwriter | normal | 8283.478 | 285.86 | 6456594 | ok |
| repeated | 100000 | xlsxwriter | constant_memory | 10226.492 | 59.64 | 7153899 | ok |
| repeated | 100000 | ruxcel | chunks | 5339.085 | 598.77 | 6261471 | ok |
| repeated | 100000 | xlsxwriter | in_memory | 8380.324 | 480.23 | 6456594 | ok |
| unique | 10000 | ruxcel | matrix | 472.377 | 103.25 | 675145 | ok |
| unique | 10000 | xlsxwriter | normal | 1277.739 | 78.36 | 1130056 | ok |
| unique | 10000 | xlsxwriter | constant_memory | 1017.840 | 42.80 | 677901 | ok |
| unique | 10000 | ruxcel | chunks | 422.133 | 89.20 | 675145 | ok |
| unique | 10000 | xlsxwriter | in_memory | 1219.981 | 99.34 | 1130056 | ok |
| unique | 100000 | ruxcel | matrix | 5870.278 | 924.18 | 6681006 | ok |
| unique | 100000 | xlsxwriter | normal | 13560.129 | 531.85 | 11247065 | ok |
| unique | 100000 | xlsxwriter | constant_memory | 10253.366 | 181.75 | 6707845 | ok |
| unique | 100000 | ruxcel | chunks | 5498.839 | 770.55 | 6681007 | ok |
| unique | 100000 | xlsxwriter | in_memory | 13526.779 | 787.57 | 11247065 | ok |
| mixed | 10000 | ruxcel | matrix | 790.736 | 107.38 | 788043 | ok |
| mixed | 10000 | xlsxwriter | normal | 1004.772 | 58.77 | 873757 | ok |
| mixed | 10000 | xlsxwriter | constant_memory | 1120.378 | 34.69 | 793861 | ok |
| mixed | 10000 | ruxcel | chunks | 845.080 | 93.89 | 788042 | ok |
| mixed | 10000 | xlsxwriter | in_memory | 1114.614 | 77.75 | 873757 | ok |
| mixed | 100000 | ruxcel | matrix | 9022.895 | 955.94 | 7739712 | ok |
| mixed | 100000 | xlsxwriter | normal | 10693.360 | 345.59 | 8671383 | ok |
| mixed | 100000 | xlsxwriter | constant_memory | 11266.849 | 97.18 | 7892403 | ok |
| mixed | 100000 | ruxcel | chunks | 8939.582 | 800.58 | 7739712 | ok |
| mixed | 100000 | xlsxwriter | in_memory | 10823.786 | 547.80 | 8671383 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series p19-pilot-xlsxwriter --pilot
python benchmarks/run.py --summary p19-pilot-xlsxwriter
```
