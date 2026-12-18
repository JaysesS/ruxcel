# 96. Сохранять внутреннюю ссылку без решётки при копировании

Type: task
Status: resolved
Blocked by: 63, 70

## What to build

Различать внутреннее назначение из location и внешнее из relationship при переносе значений. Не превращать исходное внутреннее назначение в обращение к внешнему файлу.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. В блоке A1:A3 со строками `{{#items}}`, `{{item.a}}`, `{{/items}}` создать B2 с внутренней ссылкой `#S!A1`. В исходном XML заменить `location="#S!A1"` на `location="S!A1"` без r:id. В двух копиях после подстановки ссылки превращаются во внешние связи.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить шаблон с 0, 1 и несколькими повторами, открытие, компиляцию, отсутствие лишних внешних отношений и сохранность подписей. Сопоставить чтение и XML.
- [x] Проверить иной поддержанный перенос ссылок и сохранность внешней ссылки с фрагментом. Сохранить публичный контракт новых Link.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке до исправления `-k template_repeats_internal_link_without_hash`
дал 4 падения и 2 успешных проверки. При 1 и 2 повторах оба способа
создания Template превращали `location="Report!A1"` в цель внешней связи.
Пустой блок удалялся правильно.

При чтении OOXML теперь сохраняется вид назначения в `LinkData`.
У внутренней ссылки из `location` адрес остаётся без изменений. У внешней
ссылки из relationship сохраняется фрагмент. Начальный `#` определяет вид
новой ссылки, созданной из строки или через конструктор Python `Link`.

После `bash target/ruxcel-rebuild.sh` все 6 вариантов Template прошли.
Проверены подписи, адреса и связи в XML до и после `commit()`, повторное
открытие и сортировка Table с одинаковым адресом у внутренней и внешней
ссылок. Дополнительно через Python API проверено копирование `Cell.link`
и `BatchCell.link` в новую и открытую Workbook без внешних связей.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'link or (table and sort) or template_repeats'` — 238 passed.
- `cargo test --offline --locked --manifest-path src/adapters/Cargo.toml hyperlink` — 2 passed.
- `cargo test --offline --locked --manifest-path src/domain/Cargo.toml table_sort` — 4 passed.
- `cargo fmt -- --check` для корня, adapters и domain, `ruff-check` для workbook.py и `mypy scripts/*.py` прошли.
