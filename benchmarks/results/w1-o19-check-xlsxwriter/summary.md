# W1 · w1-o19-check-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.252 | 31.11 | 6030 | ok |
| numbers | 16 | xlsxwriter | normal | 4.362 | 27.09 | 6037 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 4.405 | 27.13 | 6020 | ok |
| numbers | 16 | ruxcel | chunks | 1.205 | 31.11 | 6030 | ok |
| numbers | 16 | xlsxwriter | in_memory | 3.279 | 27.09 | 6037 | ok |
| repeated | 16 | ruxcel | matrix | 1.412 | 31.61 | 6961 | ok |
| repeated | 16 | xlsxwriter | normal | 5.600 | 27.10 | 6970 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 4.980 | 27.11 | 6220 | ok |
| repeated | 16 | ruxcel | chunks | 1.334 | 31.57 | 6961 | ok |
| repeated | 16 | xlsxwriter | in_memory | 3.916 | 27.09 | 6970 | ok |
| unique | 16 | ruxcel | matrix | 1.305 | 31.40 | 7077 | ok |
| unique | 16 | xlsxwriter | normal | 5.484 | 27.27 | 7084 | ok |
| unique | 16 | xlsxwriter | constant_memory | 4.854 | 27.05 | 6186 | ok |
| unique | 16 | ruxcel | chunks | 1.269 | 31.44 | 7077 | ok |
| unique | 16 | xlsxwriter | in_memory | 3.522 | 27.04 | 7084 | ok |
| mixed | 16 | ruxcel | matrix | 7.040 | 31.86 | 7139 | ok |
| mixed | 16 | xlsxwriter | normal | 7.337 | 27.05 | 7120 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 5.591 | 27.11 | 6580 | ok |
| mixed | 16 | ruxcel | chunks | 5.414 | 31.89 | 7139 | ok |
| mixed | 16 | xlsxwriter | in_memory | 3.840 | 27.02 | 7120 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series w1-o19-check-xlsxwriter --check
python benchmarks/run.py --summary w1-o19-check-xlsxwriter
```
