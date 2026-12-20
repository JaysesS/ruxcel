# O20 · o20-accepted-package-ctrl

[Процессы](raw.jsonl) · [Манифест](manifest.json)
Медианы пяти процессов после одного прогрева, мс и МиБ. Прирост от готового входа.
Одна диагностическая точка на процесс, мс и МиБ. Прирост от готового входа.
Для package начало перед открытием, остальные от создания. Время передачи уже входит в полное.
У lifetime включён tracemalloc. Для serial и threads результатом являются две книги.

| Вход | k | Wall | CPU | Пик | Прирост | Ввод | Вывод | Передача |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| package | 1 | 135.268 | 134.267 | 34.352 | 1.711 | 0.000 | 0.000 | 0.000 |
| package | 4 | 1446.540 | 1440.798 | 40.832 | 7.781 | 0.000 | 0.000 | 0.000 |
| package | 8 | 5317.852 | 5285.941 | 50.188 | 16.371 | 0.000 | 0.000 | 0.000 |

Ноль обозначает этап без отдельного таймера.

```bash
python benchmarks/results/o20/scenarios.py --series o20-accepted-package-ctrl --wheel target/o19/runs/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --paired --modes package --sizes 1 4 8
python benchmarks/results/o20/scenarios.py --summary o20-accepted-package-ctrl
```
