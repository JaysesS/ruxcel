# O20 · o20-accepted-package-c2

[Процессы](raw.jsonl) · [Манифест](manifest.json)
Медианы пяти процессов после одного прогрева, мс и МиБ. Прирост от готового входа.
Одна диагностическая точка на процесс, мс и МиБ. Прирост от готового входа.
Для package начало перед открытием, остальные от создания. Время передачи уже входит в полное.
У lifetime включён tracemalloc. Для serial и threads результатом являются две книги.

| Вход | k | Wall | CPU | Пик | Прирост | Ввод | Вывод | Передача |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| package | 1 | 58.862 | 58.844 | 33.852 | 1.836 | 0.000 | 0.000 | 0.000 |
| package | 4 | 212.252 | 211.698 | 40.406 | 7.699 | 0.000 | 0.000 | 0.000 |
| package | 8 | 469.187 | 468.831 | 49.164 | 15.898 | 0.000 | 0.000 | 0.000 |

Ноль обозначает этап без отдельного таймера.

```bash
python benchmarks/results/o20/scenarios.py --series o20-accepted-package-c2 --wheel target/o20/accepted-package/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --paired --modes package --sizes 1 4 8
python benchmarks/results/o20/scenarios.py --summary o20-accepted-package-c2
```
