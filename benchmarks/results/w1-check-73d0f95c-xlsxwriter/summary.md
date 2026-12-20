# W1 · w1-check-73d0f95c-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.104 | 31.62 | 6031 | ok |
| numbers | 16 | xlsxwriter | normal | 4.488 | 27.05 | 6038 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 4.755 | 27.05 | 6021 | ok |
| numbers | 16 | ruxcel | chunks | 1.205 | 31.56 | 6032 | ok |
| numbers | 16 | xlsxwriter | in_memory | 3.187 | 27.19 | 6039 | ok |
| repeated | 16 | ruxcel | matrix | 1.796 | 31.73 | 6963 | ok |
| repeated | 16 | xlsxwriter | normal | 6.109 | 27.26 | 6972 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 5.289 | 27.20 | 6222 | ok |
| repeated | 16 | ruxcel | chunks | 1.494 | 31.77 | 6963 | ok |
| repeated | 16 | xlsxwriter | in_memory | 3.263 | 27.14 | 6972 | ok |
| unique | 16 | ruxcel | matrix | 1.493 | 31.77 | 7079 | ok |
| unique | 16 | xlsxwriter | normal | 6.225 | 27.09 | 7086 | ok |
| unique | 16 | xlsxwriter | constant_memory | 8.783 | 27.05 | 6188 | ok |
| unique | 16 | ruxcel | chunks | 1.423 | 31.90 | 7079 | ok |
| unique | 16 | xlsxwriter | in_memory | 4.455 | 27.24 | 7086 | ok |
| mixed | 16 | ruxcel | matrix | 5.335 | 32.09 | 7141 | ok |
| mixed | 16 | xlsxwriter | normal | 5.723 | 27.18 | 7121 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 6.224 | 27.07 | 6581 | ok |
| mixed | 16 | ruxcel | chunks | 6.880 | 32.05 | 7140 | ok |
| mixed | 16 | xlsxwriter | in_memory | 4.358 | 27.11 | 7121 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/opt/final/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-check-73d0f95c-xlsxwriter --check
python benchmarks/run.py --summary w1-check-73d0f95c-xlsxwriter
```
