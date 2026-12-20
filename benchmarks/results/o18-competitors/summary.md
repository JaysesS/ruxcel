# O18 · o18-competitors

[Среда и вход](manifest.json) · [Процессы](raw.jsonl)

Mixed × 20, от создания книги до bytes. Пик с входом до проверки XML.
Разовая проверка без прогрева.

| Режим | Строк | мс | МиБ | XLSX, байт |
|---|---:|---:|---:|---:|
| openpyxl write_only | 100000 | 17571.407 | 104.148 | 8105668.000 |
| xlsxwriter constant_memory | 100000 | 10872.708 | 97.109 | 7892403.000 |

```bash
python benchmarks/results/o18/mixed.py --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o18-competitors --large --competitors
python benchmarks/results/o18/mixed.py --summary o18-competitors
```
