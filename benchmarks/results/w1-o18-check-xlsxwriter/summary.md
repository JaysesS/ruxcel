# W1 · w1-o18-check-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.028 | 31.15 | 6031 | ok |
| numbers | 16 | xlsxwriter | normal | 4.174 | 27.20 | 6038 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 4.311 | 27.07 | 6021 | ok |
| numbers | 16 | ruxcel | chunks | 1.159 | 31.18 | 6031 | ok |
| numbers | 16 | xlsxwriter | in_memory | 2.354 | 27.11 | 6038 | ok |
| repeated | 16 | ruxcel | matrix | 1.394 | 31.59 | 6962 | ok |
| repeated | 16 | xlsxwriter | normal | 5.384 | 27.18 | 6971 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 4.986 | 27.32 | 6221 | ok |
| repeated | 16 | ruxcel | chunks | 1.416 | 31.60 | 6962 | ok |
| repeated | 16 | xlsxwriter | in_memory | 2.977 | 27.25 | 6971 | ok |
| unique | 16 | ruxcel | matrix | 1.142 | 31.63 | 7078 | ok |
| unique | 16 | xlsxwriter | normal | 6.051 | 27.22 | 7085 | ok |
| unique | 16 | xlsxwriter | constant_memory | 4.632 | 27.10 | 6187 | ok |
| unique | 16 | ruxcel | chunks | 1.123 | 31.50 | 7078 | ok |
| unique | 16 | xlsxwriter | in_memory | 3.436 | 27.11 | 7086 | ok |
| mixed | 16 | ruxcel | matrix | 6.084 | 31.82 | 7141 | ok |
| mixed | 16 | xlsxwriter | normal | 4.688 | 27.27 | 7122 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 4.938 | 27.21 | 6582 | ok |
| mixed | 16 | ruxcel | chunks | 5.044 | 31.59 | 7141 | ok |
| mixed | 16 | xlsxwriter | in_memory | 2.922 | 27.04 | 7122 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o18-check-xlsxwriter --check
python benchmarks/run.py --summary w1-o18-check-xlsxwriter
```
