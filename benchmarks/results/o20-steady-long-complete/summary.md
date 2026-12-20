# O20 · o20-steady-long-complete

[Процессы](raw.jsonl) · [Манифест](manifest.json)

Смешанная матрица 128 × 20, 64 прогрева, затем восемь групп по 1024 выдачи.
Пары живых байтов Python и RSS в КиБ после GC. У crc ZIP проверяется
на каждой итерации. В обоих процессах проверяем итоговый архив и все ячейки.

| Режим | Точки после прогрева |
|---|---|
| bytes | [[1844, 31432], [4494, 31484], [5060, 31496], [5967, 31496], [6249, 31496], [7629, 31516], [7847, 31516], [9887, 31532]] |
| crc | [[4946, 31740], [6522, 31764], [6801, 31764], [7666, 31764], [7889, 31764], [8463, 31512], [8796, 31704], [9175, 31704]] |

```bash
python benchmarks/results/o20/steady.py --series o20-steady-long-complete --group 1024 --wheel target/o20/complete/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl
python benchmarks/results/o20/steady.py --summary o20-steady-long-complete
```
