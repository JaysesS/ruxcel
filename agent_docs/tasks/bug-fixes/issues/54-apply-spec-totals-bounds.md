# 54. Проверять строку итогов до применения ExcelTable.apply_spec

Type: task
Status: resolved
Blocked by: 35

## What to build

До изменения Table валидировать итоговый диапазон, включая ограничения Worksheet и занятость строки итогов. Сохранить только допустимые изменения и исключить потерю данных.

## Проблема и воспроизведение

На `510e283` через установленный Python API. Создать Table `A1:A2` с заголовком Value и числом 1. В A3 записать 7. В `spec = table.spec` установить `spec.totals = {'Value': 'sum'}` и вызвать `table.apply_spec(spec)`. Операция проходит, A3 по-прежнему читается как 7, но в сохранённой новой книге A3 заменяется формулой SUBTOTAL. То же при сужении A1:A3 до A1:A2 с одновременным добавлением итогов.

## Ожидаемое поведение и Acceptance criteria

- [x] Для новой и открытой книги проверить атомарный ValueError при занятой новой строке итогов в пределах и за пределами прежней Table. Проверить отложенные данные, Formula, точный диапазон и XML.
- [x] Проверить границы листа при добавлении и удалении totals совместно с изменением диапазона. Не допускать panic и некорректных адресов.
- [x] При свободной строке итоги по-прежнему можно добавить, изменить и убрать. Не считать собственные существующие итоги чужой записью. Правило о Table без строк данных обсуждается отдельно в [53](53-table-without-body.md). Сериализация открытой книги проверяется в [47](47-edited-table-totals.md).

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При удалении прежних итогов вместе с заменой диапазона на `A1:A1`
воспроизведён `PanicException`, а при `A5:A5` получен диапазон `A5:A4`.
Добавление итогов под последней строкой даёт строку 1048577. При сдвиге
`A1:B3` → `B1:C3` с итогами на третьей строке отличать собственную B3
от занятой соседней C3. Проверить и перенос итогов на другую строку.

## Answer

На `d7623d1` новая и открытая Workbook принимали занятую строку итогов.
При удалении итогов из `A1:A1` и сортировке с заголовком и итогами на
единственной строке `B1:B1` воспроизведены два пути к Rust panic.

Domain теперь учитывает прежние итоги при вычислении последней строки
и проверяет полученный диапазон через `validate_range`. После материализации
отложенных данных `apply_spec` проверяет занятость до сортировки, смены
форматов и заголовков. При сдвиге проверяются все новые ячейки строки итогов.
В её прежней части можно поменять функцию или оставить соседнее значение,
но нельзя заменить его новой функцией. Решение о пустом body остаётся в [53](53-table-without-body.md).

Проверки на пересобранном wheel CPython 3.14

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'apply_spec and (occupied_totals or invalid_totals or reuses_own_totals or moving_totals or beside_existing_totals or removes_totals_at_last_row)'` — 23 passed. Проверены отложенная Formula и cache, сохранность данных и метаданных после отказа, перенос и смена итогов, границы Worksheet, commit, повторное открытие и ZIP/XML. Последняя строка проверена в XML без чтения плотного диапазона.
- Та же команда с `-k 'table or sort or pivot'` — 224 passed. Дополнительно через Python API воспроизведены и проверены исходное число 7, сужение и отложенный `fill` в обеих книгах.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline operations` — 12 passed. Прошли `cargo fmt -- --check`, `rustfmt --check` для domain, `cargo clippy --locked --offline --all-targets -- -D warnings`, `ruff-check` и `mypy scripts/*.py`.

В [47](47-edited-table-totals.md) исправлено удаление исходной Formula
в открытой книге (`8db6d55`). Проверен цикл `sum → None → max` в той же
сессии. A3 становится пустой, повторное включение записывает
`SUBTOTAL(104,[Value])` в A3, в том числе в XML и после повторного открытия.

После ревью воспроизведены пропуски проверки занятой B3 без отдельной
XML-ячейки. Диапазон `A3:B3` может содержать общую ссылку, array или spill
Formula. Для `apply_spec` и создания Table теперь учитываются логическое
значение ячейки и группы Formula в исходных координатах до сдвига
заголовком. Смена стиля при неизменных итогах не затрагивает группу.
После очистки ссылки или группы в той же сессии итоги можно добавить.

Повторные проверки на установленном wheel

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'rejects_totals_over_grouped_cell or apply_spec_preserves_group_beside_existing_totals or open_edit_apply_spec_removes_and_restores_table_totals'` — 16 passed. Включены оба варианта `add_table`, `write_matrix`, `apply_spec`, сверка XML до и после отказа и повторное открытие.
- Та же команда с `-k 'table or sort or pivot or formula_groups or spill or range_hyperlink or apply_spec'` — 260 passed. Повторно прошли 12 тестов domain operations, форматирование, Clippy, Ruff и mypy.
