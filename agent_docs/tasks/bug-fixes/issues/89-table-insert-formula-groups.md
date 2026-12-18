# 89. Сохранять группы Formula при вставке заголовков Table

Type: task
Status: resolved
Blocked by: 31, 52

## What to build

Учитывать группы формул при вставке строки заголовков тем же способом, что и при явной вставке строк. Результат не должен зависеть от предварительного чтения Formula.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. Записать в Report!A2 число 7. На Other в A1 задать `<f t="array" ref="A1:A2">Report!A2:A3</f>`, в A2 число 0. Открыть через `open_edit_bytes`, на Report вызвать `add_table('A2:A2', TableSpec(headers=['Value']))`. У Other!A1 в XML формула сдвинута, но потеряны `t` и `ref`. После открытия разрешена запись в A2. Если сначала запросить `Other!A1.formula`, защита сохраняется.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить сдвиг ссылок и сохранность группы на другом листе без чтения и после чтения Formula. Проверить XML, связи и полную защиту диапазона после повторного открытия.
- [x] Проверить затронутую группу на самом листе, корректный сдвиг и атомарный отказ для недопустимой вставки. Сохранить проверки commit и границ.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `c9a7c7e` тест без чтения `Other!A1.formula` обнаружил потерю `t="array"`. С предварительным чтением тест прошёл. Вставка на самом Report также теряла группу `B2:B3` и допускала разрыв `B1:B2` и сдвиг `B2:B1048576` за пределы листа.

В `src/lib.rs` общая функция вставки строк загружает группы Formula до расчёта сдвига. Раньше это делал только публичный `insert_rows`, а `add_table` без итогов мог передать в проверку пустой индекс. Оба вызова проверяют требование `commit()` до вставки и сохраняют свой контекст ошибок.

В `tests/e2e/installed/workbook.py` проверены ссылка `Report!A3:A4`, XML группы и Table, связи пакета до и после commit, запрет записи в обе ячейки группы и разрешённая полная очистка после открытия. На Report проверены сдвиг `B2:B3` в `B3:B4`, доступность освободившейся ячейки и отказ без изменения данных, Tables и XML в обоих недопустимых случаях.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли 201 проверка командой `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'add_table or insert_rows or formula_groups'` и один тест `cargo test --locked --lib inserting_rows`. Прошли `cargo check --locked --lib`, `cargo fmt -- --check`, `cargo clippy --locked --lib -- -D warnings` и `ruff-check`. Для array без `ref` отдельно проверен отказ обеих операций с адресом группы и местом вставки.

После ревью на `c9c8ee6` выявлено исключение для `totals={"Value": "sum"}`. При подготовке итогов группы загружались до вставки, поэтому ошибка array без `ref` содержала только `Report!B2`. Теперь `prepare_table_totals` добавляет к ней контекст вызова `add_table: Report!A2:A2`. Тест `test_add_table_reports_array_without_range` до исправления падал только с итогами. После пересборки оба варианта прошли, данные и XML после отказа не изменились. Команда `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'add_table or table_totals or formula_groups'` прошла все 109 проверок. Повторно прошли `cargo check`, `cargo fmt`, `cargo clippy` и `ruff-check`.
