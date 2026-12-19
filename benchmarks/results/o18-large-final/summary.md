# O18 · o18-large-final

[Среда и вход](manifest.json) · [Процессы](raw.jsonl)

Mixed × 20, от создания книги до bytes. Пик с входом до проверки XML.
Разовая проверка без прогрева.

| Режим | Строк | мс | МиБ | XLSX, байт |
|---|---:|---:|---:|---:|
| ruxcel chunks | 100000 | 4628.731 | 135.414 | 7739712.000 |

```bash
python benchmarks/results/o18/mixed.py --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o18-large-final --reference o18-large-base --large
python benchmarks/results/o18/mixed.py --summary o18-large-final
```
