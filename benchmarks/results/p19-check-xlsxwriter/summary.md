# W1 · p19-check-xlsxwriter · check

Ruxcel 0.1.0 и xlsxwriter 3.3.7, CPython 3.14.0.
[Среда, режимы и хеши](manifest.json) · [Исходные данные](raw.jsonl).

От создания Workbook до закрытого XLSX в bytes. Импорт, подготовка matrix и проверка вне времени.
Пик RSS включает загрузку входа и нативную память процесса до проверки.
В normal и constant_memory временные файлы входят во время записи. В in_memory временные XML хранятся в RAM.

Эти прогоны исключены из итоговой статистики.

| Профиль | Строк | Участник | Режим | мс | Пик, МиБ | XLSX, байт | Исход |
|---|---:|---|---|---:|---:|---:|---|
| numbers | 16 | ruxcel | matrix | 1.182 | 31.13 | 6031 | ok |
| numbers | 16 | xlsxwriter | normal | 6.118 | 27.05 | 6038 | ok |
| numbers | 16 | xlsxwriter | constant_memory | 5.204 | 27.12 | 6021 | ok |
| numbers | 16 | ruxcel | chunks | 1.393 | 31.15 | 6031 | ok |
| numbers | 16 | xlsxwriter | in_memory | 5.628 | 27.07 | 6038 | ok |
| repeated | 16 | ruxcel | matrix | 1.494 | 31.64 | 6962 | ok |
| repeated | 16 | xlsxwriter | normal | 5.911 | 27.02 | 6971 | ok |
| repeated | 16 | xlsxwriter | constant_memory | 5.180 | 27.20 | 6221 | ok |
| repeated | 16 | ruxcel | chunks | 1.379 | 31.56 | 6962 | ok |
| repeated | 16 | xlsxwriter | in_memory | 4.115 | 27.23 | 6971 | ok |
| unique | 16 | ruxcel | matrix | 1.695 | 31.56 | 7078 | ok |
| unique | 16 | xlsxwriter | normal | 6.917 | 27.21 | 7085 | ok |
| unique | 16 | xlsxwriter | constant_memory | 5.332 | 27.18 | 6187 | ok |
| unique | 16 | ruxcel | chunks | 1.927 | 31.75 | 7078 | ok |
| unique | 16 | xlsxwriter | in_memory | 4.721 | 27.20 | 7085 | ok |
| mixed | 16 | ruxcel | matrix | 7.200 | 31.95 | 7140 | ok |
| mixed | 16 | xlsxwriter | normal | 7.291 | 27.26 | 7121 | ok |
| mixed | 16 | xlsxwriter | constant_memory | 6.287 | 27.08 | 6581 | ok |
| mixed | 16 | ruxcel | chunks | 6.599 | 31.94 | 7140 | ok |
| mixed | 16 | xlsxwriter | in_memory | 4.711 | 27.04 | 7121 | ok |

Для новых измерений укажите свободный ID серии.

```bash
python benchmarks/run.py --case W1 --pair xlsxwriter --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series p19-check-xlsxwriter --check
python benchmarks/run.py --summary p19-check-xlsxwriter
```
