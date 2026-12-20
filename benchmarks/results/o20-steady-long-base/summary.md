# O20 · o20-steady-long-base

[Процессы](raw.jsonl) · [Манифест](manifest.json)

Смешанная матрица 128 × 20, 64 прогрева, затем восемь групп по 1024 выдачи.
Пары живых байтов Python и RSS в КиБ после GC. У crc ZIP проверяется
на каждой итерации. В обоих процессах проверяем итоговый архив и все ячейки.

| Режим | Точки после прогрева |
|---|---|
| bytes | [[192, 31896], [379, 31928], [566, 31936], [753, 31936], [940, 31936], [1100, 31936], [1228, 31936], [1356, 31936]] |
| crc | [[192, 32424], [379, 32424], [566, 32424], [753, 32424], [940, 32424], [1159, 32424], [1346, 32424], [1533, 32424]] |

```bash
python benchmarks/results/o20/steady.py --series o20-steady-long-base --group 1024 --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl
python benchmarks/results/o20/steady.py --summary o20-steady-long-base
```
