# O18 · o18-mixed-ctrl

[Среда и вход](manifest.json) · [Процессы](raw.jsonl)

Mixed × 20, от создания книги до bytes. Пик с входом до проверки XML.
Медиана и диапазон пяти процессов после прогрева. В рейтинг W1 не входит.

| Режим | Строк | мс | МиБ | XLSX, байт |
|---|---:|---:|---:|---:|
| ruxcel chunks | 10000 | 825.865 [787.574–908.733] | 94.000 [93.871–94.086] | 788042.000 [788042.000–788042.000] |

```bash
python benchmarks/results/o18/mixed.py --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o18-mixed-ctrl --reference o18-mixed-a
python benchmarks/results/o18/mixed.py --summary o18-mixed-ctrl
```
