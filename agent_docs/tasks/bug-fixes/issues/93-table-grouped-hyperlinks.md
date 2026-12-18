# 93. Учитывать диапазоны гиперссылок при сортировке и удалении Table

Type: task
Status: claimed
Blocked by: 27, 37, 63

## What to build

Вычитать удаляемую область из групповой ссылки и переносить затронутые части ссылок при перестановке строк Table. При проверке ключей сортировки учитывать логический тип ячейки.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. В Table A1:C3 задать Rank, Link, L2 и строки `[2, Link('https://example.com','two'), 'z']`, `[1, 'one', 'a']`. В XML расширить `hyperlink ref="B2"` до B2:C2. После `open_edit_bytes` сортировка по Rank оставляет исходную ссылку, добавляет B3 и теряет C3. Сортировка по L2 ошибочно проходит. Удаление Table оставляет ссылку.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить горизонтальную и вертикальную области при apply_spec, add_table с сортировкой и delete. При ссылке в ключе требуется атомарный отказ. Значения вне Table сохраняются.
- [x] Сопоставить тип, URL и подписи в памяти, при чтении после сохранения, в XML и relationships. Перестановка и удаление не должны распространять ссылку на соседние данные. Сохранить разреженную обработку незатронутой области.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке до исправления сортировка по подписи внутри ссылки
проходила, сортировка по Rank оставляла исходную область и дублировала её
первую ячейку, а удаление Table сохраняло ссылку. При перестановке обычной
ссылки и ссылки над Formula после сохранения обе вели на один URL.

`apply_spec` и `add_table` проверяют логический тип ключа до перестановки
или вставки заголовка. При сортировке пересечение гиперссылки с телом Table
следует той же перестановке строк, что и значения. Удаление вычитает всю
Table из области ссылки. Незатронутые части остаются прямоугольниками,
включая `B5:B1048576`. Патчер переносит исходные гиперссылки до записи новых
ссылок на их прежних местах и сохраняет формулу с кешем под ссылкой.

После `bash target/ruxcel-rebuild.sh` проверены значения и типы, подписи,
URL, XML листа и relationships. Команда
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'link or table_sort or sort_table or table_delete or table_apply_spec or insert_rows or clear_range or add_table' --tb=short`
дала 403 passed, включая 17 случаев этой задачи.
`cargo test --offline --locked --manifest-path src/domain/Cargo.toml table_sort`
дал 4 passed. Прошли `cargo fmt -- --check` для всех четырёх manifests,
`cargo clippy --locked --offline --all-targets -- -D warnings` для domain,
application и adapters и хук `ruff-check` для изменённого Python-файла.
