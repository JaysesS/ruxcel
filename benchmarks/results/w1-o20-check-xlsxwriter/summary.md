# W1 · w1-o20-check-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.092 | 31.05 | 6030 | ok |
| numbers | 16 | xlsxwriter | normal | 4.494 | 27.21 | 6037 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 5.937 | 27.04 | 6020 | ok |
| numbers | 16 | ruxcel | chunks | 1.250 | 31.04 | 6030 | ok |
| numbers | 16 | xlsxwriter | in_memory | 4.267 | 26.98 | 6037 | ok |
| repeated | 16 | ruxcel | matrix | 1.265 | 30.99 | 6960 | ok |
| repeated | 16 | xlsxwriter | normal | 5.673 | 27.17 | 6970 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 4.653 | 27.27 | 6220 | ok |
| repeated | 16 | ruxcel | chunks | 1.244 | 31.00 | 6960 | ok |
| repeated | 16 | xlsxwriter | in_memory | 3.034 | 27.16 | 6970 | ok |
| unique | 16 | ruxcel | matrix | 1.336 | 31.01 | 7076 | ok |
| unique | 16 | xlsxwriter | normal | 5.728 | 27.21 | 7084 | ok |
| unique | 16 | xlsxwriter | constant_memory | 6.541 | 27.20 | 6186 | ok |
| unique | 16 | ruxcel | chunks | 1.459 | 31.18 | 7076 | ok |
| unique | 16 | xlsxwriter | in_memory | 3.510 | 27.04 | 7084 | ok |
| mixed | 16 | ruxcel | matrix | 2.706 | 31.20 | 7138 | ok |
| mixed | 16 | xlsxwriter | normal | 5.778 | 27.17 | 7120 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 5.642 | 27.18 | 6580 | ok |
| mixed | 16 | ruxcel | chunks | 2.596 | 31.18 | 7139 | ok |
| mixed | 16 | xlsxwriter | in_memory | 3.624 | 27.08 | 7120 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-check-xlsxwriter --check
python benchmarks/run.py --summary w1-o20-check-xlsxwriter
```
