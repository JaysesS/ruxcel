# O18 · o18-mixed-accepted-ctrl

[Среда и вход](manifest.json) · [Процессы](raw.jsonl)

Mixed × 20, от создания книги до bytes. Пик с входом до проверки XML.
Медиана и диапазон пяти процессов после прогрева. В рейтинг W1 не входит.

| Режим | Строк | мс | МиБ | XLSX, байт |
|---|---:|---:|---:|---:|
| ruxcel chunks | 10000 | 827.336 [819.591–878.338] | 94.098 [93.914–94.184] | 788042.000 [788042.000–788043.000] |

```bash
python benchmarks/results/o18/mixed.py --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o18-mixed-accepted-ctrl --reference o18-mixed-a
python benchmarks/results/o18/mixed.py --summary o18-mixed-accepted-ctrl
```
