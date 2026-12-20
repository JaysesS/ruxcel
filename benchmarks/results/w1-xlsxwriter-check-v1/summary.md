# W1 · w1-xlsxwriter-check-v1 · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 2.658 | 32.17 | 6030 | ok |
| numbers | 16 | xlsxwriter | normal | 6.154 | 26.96 | 6037 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 4.427 | 27.12 | 6020 | ok |
| numbers | 16 | ruxcel | chunks | 2.266 | 32.04 | 6030 | ok |
| numbers | 16 | xlsxwriter | in_memory | 3.001 | 26.87 | 6037 | ok |
| repeated | 16 | ruxcel | matrix | 2.571 | 32.15 | 6961 | ok |
| repeated | 16 | xlsxwriter | normal | 5.910 | 27.12 | 6970 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 5.119 | 26.74 | 6220 | ok |
| repeated | 16 | ruxcel | chunks | 2.731 | 32.18 | 6961 | ok |
| repeated | 16 | xlsxwriter | in_memory | 6.862 | 26.84 | 6970 | ok |
| unique | 16 | ruxcel | matrix | 2.626 | 32.26 | 7077 | ok |
| unique | 16 | xlsxwriter | normal | 4.979 | 27.13 | 7084 | ok |
| unique | 16 | xlsxwriter | constant_memory | 5.891 | 27.02 | 6186 | ok |
| unique | 16 | ruxcel | chunks | 2.479 | 32.25 | 7077 | ok |
| unique | 16 | xlsxwriter | in_memory | 4.531 | 26.91 | 7084 | ok |
| mixed | 16 | ruxcel | matrix | 6.046 | 32.39 | 7139 | ok |
| mixed | 16 | xlsxwriter | normal | 5.934 | 26.95 | 7120 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 6.048 | 27.17 | 6581 | ok |
| mixed | 16 | ruxcel | chunks | 4.806 | 32.45 | 7140 | ok |
| mixed | 16 | xlsxwriter | in_memory | 3.490 | 26.80 | 7121 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --pair xlsxwriter --case W1 --check --series w1-xlsxwriter-check-v1 --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl
python benchmarks/run.py --summary w1-xlsxwriter-check-v1
```
