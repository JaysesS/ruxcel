# W1 · w1-combined-check-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 3.420 | 31.88 | 6031 | ok |
| numbers | 16 | xlsxwriter | normal | 6.846 | 27.15 | 6038 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 6.575 | 27.08 | 6021 | ok |
| numbers | 16 | ruxcel | chunks | 4.423 | 31.77 | 6031 | ok |
| numbers | 16 | xlsxwriter | in_memory | 3.838 | 26.90 | 6038 | ok |
| repeated | 16 | ruxcel | matrix | 2.947 | 31.81 | 6961 | ok |
| repeated | 16 | xlsxwriter | normal | 5.332 | 27.13 | 6970 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 7.107 | 26.99 | 6220 | ok |
| repeated | 16 | ruxcel | chunks | 3.197 | 31.77 | 6961 | ok |
| repeated | 16 | xlsxwriter | in_memory | 4.628 | 27.09 | 6970 | ok |
| unique | 16 | ruxcel | matrix | 3.053 | 31.93 | 7077 | ok |
| unique | 16 | xlsxwriter | normal | 8.374 | 27.18 | 7084 | ok |
| unique | 16 | xlsxwriter | constant_memory | 6.394 | 27.04 | 6186 | ok |
| unique | 16 | ruxcel | chunks | 2.885 | 31.81 | 7077 | ok |
| unique | 16 | xlsxwriter | in_memory | 4.139 | 26.85 | 7084 | ok |
| mixed | 16 | ruxcel | matrix | 5.770 | 32.20 | 7139 | ok |
| mixed | 16 | xlsxwriter | normal | 6.166 | 27.06 | 7120 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 6.114 | 27.01 | 6580 | ok |
| mixed | 16 | ruxcel | chunks | 5.312 | 32.24 | 7139 | ok |
| mixed | 16 | xlsxwriter | in_memory | 3.676 | 26.95 | 7120 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl --series w1-combined-check-xlsxwriter --check
python benchmarks/run.py --summary w1-combined-check-xlsxwriter
```
