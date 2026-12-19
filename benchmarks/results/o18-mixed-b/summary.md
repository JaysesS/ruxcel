# O18 · o18-mixed-b

[Среда и вход](manifest.json) · [Процессы](raw.jsonl)

Mixed × 20, от создания книги до bytes. Пик с входом до проверки XML.
Медиана и диапазон пяти процессов после прогрева. В рейтинг W1 не входит.

| Режим | Строк | мс | МиБ | XLSX, байт |
|---|---:|---:|---:|---:|
| ruxcel chunks | 10000 | 771.119 [738.683–830.141] | 93.973 [93.945–94.074] | 788041.000 [788039.000–788041.000] |

```bash
python benchmarks/results/o18/mixed.py --wheel target/perf19/release/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o18-mixed-b --reference o18-mixed-a
python benchmarks/results/o18/mixed.py --summary o18-mixed-b
```
