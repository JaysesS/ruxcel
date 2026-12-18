# 100. Не переназначать оборванные гиперссылки при записи соседней ячейки

Type: task
Status: claimed
Blocked by: 63, 72

## What to build

Если для hyperlink указан r:id, проверить наличие соответствующего отношения и его тип до выдачи нового файла. Не допускать присвоения старой ячейке нового URL.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. В Data!A1 записать `Link('https://old.example/', 'Keep me')`. В связях листа изменить Id с rId1 на other. После открытия для редактирования записать в B1 ссылку на `https://new.example/`. После сохранения A1 также ссылается на новый URL. Связь с неверным Type тоже принималась.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить отсутствующий файл связей, отсутствующий ID и неподходящий Type. Обеспечить OSError без повреждения исходного файла и без выдачи изменённого XLSX.
- [x] Проверить допустимое повторное использование ID, внутреннюю location без r:id, фрагмент внешней ссылки, независимую проверку XML и повторное открытие. Учитывать исходный контракт metadata потока.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

Reader пропускал оборванный `r:id` или принимал `location` за внутреннюю
ссылку. Патчер затем мог назначить этот ID соседней ячейке. Теперь при
открытии Workbook каждый `r:id` гиперссылки требует отношения типа
`hyperlink` с непустым `Target`. При ошибке открытие завершается `OSError`
до правок и выдачи XLSX. Исходный файл проверен побайтно.

С `metadata=False` поток по-прежнему читает подпись как TEXT. При
`metadata=True` неверная связь в выбранном диапазоне даёт `ValueError`
на первом `next()`. Запись B1 рядом со ссылками с общим ID проверена
через ZIP/XML, повторное открытие и поток вместе с фрагментом URL и
внутренней `location` без ID.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'link or invalid_relationship'` — 200 тестов.
- `cargo test --locked --offline --manifest-path src/adapters/Cargo.toml hyperlink` — 2 теста.
- `cargo fmt` в режиме проверки, Clippy с `-D warnings` для adapters и `ruff-check` для installed E2E.
