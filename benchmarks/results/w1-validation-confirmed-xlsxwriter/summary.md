# W1 · w1-validation-confirmed-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 3.453 | 31.84 | 6030 | ok |
| numbers | 16 | xlsxwriter | normal | 5.773 | 27.12 | 6038 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 5.564 | 27.06 | 6021 | ok |
| numbers | 16 | ruxcel | chunks | 3.065 | 31.98 | 6030 | ok |
| numbers | 16 | xlsxwriter | in_memory | 3.196 | 26.96 | 6038 | ok |
| repeated | 16 | ruxcel | matrix | 3.254 | 31.86 | 6961 | ok |
| repeated | 16 | xlsxwriter | normal | 7.028 | 27.21 | 6971 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 7.416 | 27.07 | 6221 | ok |
| repeated | 16 | ruxcel | chunks | 4.241 | 31.71 | 6961 | ok |
| repeated | 16 | xlsxwriter | in_memory | 3.913 | 27.10 | 6971 | ok |
| unique | 16 | ruxcel | matrix | 3.246 | 31.90 | 7078 | ok |
| unique | 16 | xlsxwriter | normal | 7.223 | 27.03 | 7085 | ok |
| unique | 16 | xlsxwriter | constant_memory | 6.227 | 27.16 | 6187 | ok |
| unique | 16 | ruxcel | chunks | 4.098 | 31.73 | 7078 | ok |
| unique | 16 | xlsxwriter | in_memory | 5.476 | 27.24 | 7085 | ok |
| mixed | 16 | ruxcel | matrix | 11.759 | 32.39 | 7139 | ok |
| mixed | 16 | xlsxwriter | normal | 7.248 | 27.07 | 7121 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 6.277 | 27.11 | 6581 | ok |
| mixed | 16 | ruxcel | chunks | 8.895 | 32.38 | 7139 | ok |
| mixed | 16 | xlsxwriter | in_memory | 6.178 | 27.03 | 7121 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/e50/distributions/ruxcel-0.1.0-cp314-cp314-linux_x86_64.whl --series w1-validation-confirmed-xlsxwriter --check
python benchmarks/run.py --summary w1-validation-confirmed-xlsxwriter
```
