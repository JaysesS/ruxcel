# W1 · w1-o20-repeat-check-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.162 | 31.09 | 6031 | ok |
| numbers | 16 | xlsxwriter | normal | 6.761 | 27.07 | 6037 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 4.855 | 27.16 | 6020 | ok |
| numbers | 16 | ruxcel | chunks | 1.252 | 31.22 | 6029 | ok |
| numbers | 16 | xlsxwriter | in_memory | 3.104 | 26.93 | 6037 | ok |
| repeated | 16 | ruxcel | matrix | 1.447 | 31.29 | 6960 | ok |
| repeated | 16 | xlsxwriter | normal | 5.522 | 27.34 | 6970 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 6.552 | 27.09 | 6220 | ok |
| repeated | 16 | ruxcel | chunks | 1.505 | 31.14 | 6961 | ok |
| repeated | 16 | xlsxwriter | in_memory | 4.153 | 27.18 | 6970 | ok |
| unique | 16 | ruxcel | matrix | 1.532 | 31.23 | 7077 | ok |
| unique | 16 | xlsxwriter | normal | 5.549 | 27.08 | 7084 | ok |
| unique | 16 | xlsxwriter | constant_memory | 5.793 | 27.26 | 6186 | ok |
| unique | 16 | ruxcel | chunks | 1.781 | 31.23 | 7077 | ok |
| unique | 16 | xlsxwriter | in_memory | 4.385 | 27.20 | 7084 | ok |
| mixed | 16 | ruxcel | matrix | 2.771 | 31.38 | 7139 | ok |
| mixed | 16 | xlsxwriter | normal | 6.335 | 27.13 | 7120 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 7.121 | 27.14 | 6580 | ok |
| mixed | 16 | ruxcel | chunks | 2.922 | 31.18 | 7139 | ok |
| mixed | 16 | xlsxwriter | in_memory | 5.714 | 27.15 | 7120 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o20-repeat-check-xlsxwriter --check
python benchmarks/run.py --summary w1-o20-repeat-check-xlsxwriter
```
