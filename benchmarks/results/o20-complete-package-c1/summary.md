# O20 · o20-complete-package-c1

[Процессы](raw.jsonl) · [Манифест](manifest.json)
Медианы пяти процессов после одного прогрева, мс и МиБ. Прирост от готового входа.
Одна диагностическая точка на процесс, мс и МиБ. Прирост от готового входа.
Для package начало перед открытием, остальные от создания. Время передачи уже входит в полное.
У lifetime включён tracemalloc. Для serial и threads результатом являются две книги.

| Вход | k | Wall | CPU | Пик | Прирост | Ввод | Вывод | Передача |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| package | 1 | 55.606 | 55.545 | 34.027 | 1.871 | 0.000 | 0.000 | 0.000 |
| package | 4 | 225.379 | 225.186 | 40.531 | 7.871 | 0.000 | 0.000 | 0.000 |
| package | 8 | 429.717 | 429.599 | 49.223 | 15.898 | 0.000 | 0.000 | 0.000 |

Ноль обозначает этап без отдельного таймера.

```bash
python benchmarks/results/o20/scenarios.py --series o20-complete-package-c1 --wheel target/o20/complete-package/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --paired --modes package --sizes 1 4 8
python benchmarks/results/o20/scenarios.py --summary o20-complete-package-c1
```
