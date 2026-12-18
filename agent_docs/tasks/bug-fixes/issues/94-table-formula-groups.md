# 94. Учитывать группы Formula при изменении и удалении Table

Type: task
Status: resolved
Blocked by: 27, 35, 56, 89

## What to build

Учитывать группы до изменения ячеек при сортировке и удалении Table. Для затронутой shared-группы сохранять корректные независимые формулы. Сохранить действующие правила для legacy array и spill.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. В B1:C3 задать заголовки Rank, V и строки `[2, Formula('=A2',100)]`, `[1,400]`. В D2 задать Formula `=B2` с кешем 2. Заменить XML формул на shared C2:D2 с anchor C2. После открытия и `add_table` над B1:C3 с сортировкой по Rank либо delete после создания без сортировки D2 остаётся без anchor. Сохранённая книга не открывается.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить add_table с сортировкой, apply_spec и delete. Сопоставить выражения и кеши внутри и вне диапазона, в XML и при повторном открытии. Проверить связи и повторную сериализацию.
- [x] Для частичного пересечения array и недопустимой правки spill обеспечить отказ без изменения таблицы и соседних ячеек. Проверить независимость от предварительного чтения Formula и совместимость со вставкой заголовков.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке до исправления все шесть вариантов с C2:D2 оставляли
в XML ссылку D2 на утраченную shared-группу. Сортировка и удаление меняли
ячейки в пределах Table без обработки остальных участников группы.
При удалении либо замене итогов через `apply_spec` такая же ошибка возникала
в D4 для shared C4:D4.

Теперь до изменений проверяются исходное тело сортировки и изменяемые
ячейки итогов. При вставке заголовков shared-группы раскрывает сам сдвиг.
Удаление Table использует проверку затронутой части группы из merge.
Можно удалить legacy array целиком либо только anchor spill. Недопустимое
пересечение и превышение 8 192 символов в сохраняемом самостоятельном
выражении приводят к `ValueError` до изменения данных.

Проверены выражения, кеши, исходный и повторный XML, связи пакета,
открытие сохранённых bytes, независимость от чтения Formula, вставка
заголовков и неизменность ячеек и Table после отказа.

- После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли 34 новых случая.
  Команда `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'table or merge or formula_group or shared_formula or spill or array_formula or range_clear' --tb=short` дала 704 passed.
- `cargo test --offline --locked --manifest-path src/domain/Cargo.toml -- operations::tests table_sort::tests` дал 16 passed.
- Прошли `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings` для основного и domain crates, хук `ruff-check` и `mypy scripts/*.py` для трёх файлов.

### После ревью `9818e92`

На `9c21ded` оба варианта `test_insert_rows_rejects_oversized_shared_formula_outside_table`
воспроизвели пропуск проверки для группы D2:E2 справа от Table. При вставке
строки 2 явно или через заголовки `add_table` текст E2 не менялся, но
самостоятельное выражение с AA1 в E3 занимало 8 193 символа.

Теперь перед сдвигом листа проверяется итоговый текст всех формул, которые
вставка запишет отдельно. При отказе ошибка называет операцию и исходную
ячейку `Report!E2`. Данные, Table и XML не меняются. Вставка строки 5
сохраняет shared-группу. Отдельно через установленный API проверены допустимые
8 192 символа в E3 для обеих операций и отказ при раскрытии группы на другом
листе из-за изменения ссылки одного из её участников.

После `bash target/ruxcel-rebuild.sh` оба новых варианта прошли.
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'insert_rows or add_table or shifted_formula_length or oversized_shared_formula or table_sort_after_header_insert or table_rejects_partial_formula_group' --tb=short`
дал 233 passed. Прошли 12 тестов `operations::tests`, форматирование и Clippy
для domain, хук `ruff-check` и проверка типов трёх скриптов.
