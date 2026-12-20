# O19 · o19-edit-a

[Среда](manifest.json) · [Процессы](raw.jsonl)

Диагностика с явным commit. Время в мс, RSS в МиБ, размер в байтах.
Медиана [min–max] пяти процессов после прогрева.

| Профиль | Строк | Режим | write (мс) | commit (мс) | export (мс) | elapsed (мс) | empty (МиБ) | rss (МиБ) | pending (МиБ) | committed (МиБ) | ready (МиБ) | after (МиБ) | peak (МиБ) | size_bytes | random (мс) | sequential (мс) | scattered (мс) | rewrite (мс) | read (МиБ) | scattered (МиБ) |
|---|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| numbers | 10000 | edit | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| repeated | 10000 | edit | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| unique | 10000 | edit | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |
| mixed | 10000 | edit | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — | — |

```bash
python benchmarks/results/o19/phases.py --wheel target/o18/wheels/ruxcel-0.1.0-cp314-cp314-manylinux_2_34_x86_64.whl --series o19-edit-a --edit
python benchmarks/results/o19/phases.py --summary o19-edit-a
```

Серия остановлена при ошибке. Причина в raw.jsonl.
