# O20 · o20-release-package-c2

[Процессы](raw.jsonl) · [Манифест](manifest.json)
Медианы пяти процессов после одного прогрева, мс и МиБ. Прирост от готового входа.
Одна диагностическая точка на процесс, мс и МиБ. Прирост от готового входа.
Для package начало перед открытием, остальные от создания. Время передачи уже входит в полное.
У lifetime включён tracemalloc. Для serial и threads результатом являются две книги.

| Вход | k | Wall | CPU | Пик | Прирост | Ввод | Вывод | Передача |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| package | 1 | 55.012 | 54.530 | 34.113 | 1.871 | 0.000 | 0.000 | 0.000 |
| package | 4 | 214.767 | 214.498 | 40.562 | 7.680 | 0.000 | 0.000 | 0.000 |
| package | 8 | 429.340 | 428.393 | 49.422 | 15.898 | 0.000 | 0.000 | 0.000 |

Ноль обозначает этап без отдельного таймера.

```bash
python benchmarks/results/o20/scenarios.py --series o20-release-package-c2 --wheel target/o20/release-package/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --paired --modes package --sizes 1 4 8
python benchmarks/results/o20/scenarios.py --summary o20-release-package-c2
```
