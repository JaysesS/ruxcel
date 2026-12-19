# O18 · o18-mixed-h1

[Среда и вход](manifest.json) · [Процессы](raw.jsonl)

Mixed × 20, от создания книги до bytes. Пик с входом до проверки XML.
Медиана и диапазон пяти процессов после прогрева. В рейтинг W1 не входит.

| Режим | Строк | мс | МиБ | XLSX, байт |
|---|---:|---:|---:|---:|
| ruxcel chunks | 10000 | 452.134 [435.125–476.171] | 42.648 [42.520–42.699] | 788042.000 [788042.000–788043.000] |

```bash
python benchmarks/results/o18/mixed.py --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o18-mixed-h1 --reference o18-mixed-a
python benchmarks/results/o18/mixed.py --summary o18-mixed-h1
```
