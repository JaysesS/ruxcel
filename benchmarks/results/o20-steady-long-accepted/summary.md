# O20 · o20-steady-long-accepted

[Процессы](raw.jsonl) · [Манифест](manifest.json)

Смешанная матрица 128 × 20, 64 прогрева, затем восемь групп по 1024 выдачи.
Пары живых байтов Python и RSS в КиБ после GC. У crc ZIP проверяется
на каждой итерации. В обоих процессах проверяем итоговый архив и все ячейки.

| Режим | Точки после прогрева |
|---|---|
| bytes | [[2584, 31564], [3654, 31608], [3939, 31608], [4512, 31608], [4697, 31608], [5548, 31608], [5780, 31612], [5967, 31612]] |
| crc | [[2872, 31628], [6976, 31668], [9119, 31548], [10023, 31548], [10255, 31548], [11458, 31548], [11740, 31548], [11973, 31548]] |

```bash
python benchmarks/results/o20/steady.py --series o20-steady-long-accepted --group 1024 --wheel target/o20/accepted/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl
python benchmarks/results/o20/steady.py --summary o20-steady-long-accepted
```
