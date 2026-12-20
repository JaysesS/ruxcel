# O20 · o20-release-package-c1

[Процессы](raw.jsonl) · [Манифест](manifest.json)
Медианы пяти процессов после одного прогрева, мс и МиБ. Прирост от готового входа.
Одна диагностическая точка на процесс, мс и МиБ. Прирост от готового входа.
Для package начало перед открытием, остальные от создания. Время передачи уже входит в полное.
У lifetime включён tracemalloc. Для serial и threads результатом являются две книги.

| Вход | k | Wall | CPU | Пик | Прирост | Ввод | Вывод | Передача |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| package | 1 | 57.172 | 57.144 | 34.176 | 1.867 | 0.000 | 0.000 | 0.000 |
| package | 4 | 231.596 | 231.550 | 40.578 | 7.770 | 0.000 | 0.000 | 0.000 |
| package | 8 | 458.986 | 457.374 | 49.438 | 15.902 | 0.000 | 0.000 | 0.000 |

Ноль обозначает этап без отдельного таймера.

```bash
python benchmarks/results/o20/scenarios.py --series o20-release-package-c1 --wheel target/o20/release-package/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --paired --modes package --sizes 1 4 8
python benchmarks/results/o20/scenarios.py --summary o20-release-package-c1
```
