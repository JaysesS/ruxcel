# 87. Обновлять границы данных открытого листа при сохранении

Type: task
Status: resolved
Blocked by: 31, 47

## What to build

Согласовать `worksheet/dimension@ref` открытой Workbook с реально сохраняемыми ячейками. Потребители, читающие только объявленный диапазон, должны видеть записанные, сдвинутые и сгенерированные значения. Не менять контракт Workbook и чтения исходного файла.

## Проблема и воспроизведение

На `24f8e36` через установленный Python API. Создать лист Input с текстом start в B2, открыть через `Workbook.open_edit_bytes`, записать finish в E8, сохранить. XML содержит обе ячейки, но `dimension` по-прежнему указывает только на B2. При обходе `load_workbook(path, read_only=True).active.values` через независимый openpyxl 3.1.5 виден только start. В обычном режиме видны оба текста. То же для C2 и B3. В [комплекте E46](../../excel-engine/desktop-excel-checklist.md) после вставки End смещается в B8 за `B1:D7`, а при добавлении итогов в edited и rendered исчезают из потоковой выдачи строки A3 и A4:I4.

## Ожидаемое поведение и Acceptance criteria

- [x] Воспроизвести на установленном API, проверить выход вверх, влево, вниз и вправо, вставку строк, Table с итогами и результат Template. Сверить ZIP/XML и повторное открытие, запись в файл и bytes, повторное сохранение.
- [x] Не оставлять объявленный диапазон, исключающий сохранённые ячейки. Учесть пустое содержимое, очистку, прямые стили, одиночную ячейку, префиксы, отсутствие необязательного dimension и неизменённые листы. Не обрабатывать чужие элементы с тем же локальным именем. Не обходить сетку пустых ячеек.
- [x] Сохранить корректные связи и исходные объекты. Проверить видимость последней строки в файлах E46. Проверка сторонним reader выполняется отдельно, без новой зависимости проекта.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Answer

На установленной сборке `f4a864a` пять вариантов записи из B2 оставляли
`dimension ref="B2"`. OOXML Patcher менял ячейки, сохраняя исходные
границы. После вставок, очистки, повторов Template, правок значений и
прямых стилей он вычисляет границы по конечным `sheetData/row/c` изменённого
листа. Включает пустые ячейки со стилем, в том числе без явного адреса.
Для одной ячейки записывает её адрес, для пустого листа — `A1`.
У существующего `worksheet/dimension` меняет только `ref`. Если элемента
нет, сохраняет его отсутствие.

Проверки на пересобранном wheel CPython 3.14 прошли.

- `python -m pytest -q tests/e2e/installed/workbook.py -k 'sheet_dimension or test_desktop_ or test_excel_acceptance_ or open_sparse_worksheet_round_trip or test_open_edit_insert_rows or test_open_edit_clear or test_clear_after_repeat_and_insert or test_open_edit_writes_first_cell_in_empty_sheet or test_open_edit_restyles_cleared_cells or test_table_totals_patch or test_open_edit_apply_spec_removes_and_restores_table_totals or test_template_shrinking_rows_frees_space_at_last_row or test_range_clear_sparse'` — 85 тестов. Отдельно проверены XML и повторное открытие разреженного листа B2:XFD1048576.
- В отдельной среде openpyxl 3.1.5 при `read_only=True` и обычном чтении видны оба текста для A1, B3, C2 и E8. Потоковое чтение всех 13 файлов E46 подтвердило последнюю строку, включая `End` в B7 до и B8 после каждой вставки и формулы итогов в Report!A3 и Fields!A4:I4 у created, edited и rendered. Ручная приёмка desktop Excel остаётся в E46.
- Пройдены `cargo fmt`, `cargo check`, Clippy с `-D warnings`, тест адаптера `patches_opened_workbook_without_python`, Ruff, `mypy scripts/*.py` и `python -m mypy --strict tests/e2e/installed/workbook.py`.

### Исправления после ревью `6244768`

На сборке `3b24266` после локального `xmlns=""` у парного `dimension`
или `c` запись G8 оставляла диапазон A1 либо E8. Пропуск поддерева
через `read_to_end` оставлял локальное пространство имён активным для
соседних элементов. Теперь при пропуске учитываются события конца элементов.

При совпадении адресов патчер мог заменить чужой `c` либо вернуть
`unbound worksheet namespace`. Поиск и правка строк и ячеек учитывают
пространство имён корня листа. При повторном открытии и в `scan_batches`
чужое значение не появляется на месте очищенной или пустой оформленной ячейки.
Проверены Strict, Transitional и элементы без пространства имён.

В 15 новых случаях проверены локальные объявления, чужие поддеревья,
запись, прямой Style, очистка и вставка строки. Расширенная выборка
`python -m pytest -q tests/e2e/installed/workbook.py -k 'sheet_dimension or test_desktop_ or test_excel_acceptance_ or open_sparse_worksheet_round_trip or test_open_edit_insert_rows or test_open_edit_clear or test_clear_after_repeat_and_insert or test_open_edit_writes_first_cell_in_empty_sheet or test_open_edit_restyles_cleared_cells or test_table_totals_patch or test_open_edit_apply_spec_removes_and_restores_table_totals or test_template_shrinking_rows_frees_space_at_last_row or test_range_clear_sparse or namespace or prefixed or shared_strings or extension or test_open_edit_keeps or test_open_edit_applies or test_open_edit_preserves or test_open_edit_style or test_worksheet_readers_reject_missing_root or test_open_edit_add_worksheet or test_template_repeats or test_template_moves or test_template_clears or scan_batches or test_batch_config or shared_formula or test_worksheet_cdata'`
прошла полностью (391 тест). Прошли 21 тест `ruxcel-adapters`, Cargo fmt,
check, Clippy с `-D warnings`, Ruff и `python -m mypy --strict tests/e2e/installed/workbook.py`.

### Исправления после ревью `9a2b1df`

На этой сборке `Worksheet.clear()` стирала содержимое чужого `sheetData`
рядом с основным. Теперь очистка выбирает разделы в пространстве имён
корня листа. При ленивой загрузке Formula groups исходный XML проходит
тот же отбор ячеек, что и при чтении значений. Чужой `c` с array Formula
для G8:H8 больше не блокирует запись в G8.

На листе Transitional проверены соседний `sheetData` из Strict и без
пространства имён, а также `x:c` из Strict и `urn:other`. В этих случаях
сохранность чужого XML проверена отдельно от значений после повторного
открытия. Совместимость с произвольными расширениями OOXML остаётся
за пределами проверки.

Прошли четыре новые регрессии и смежные проверки (всего 295 тестов)
через `python -m pytest -q tests/e2e/installed/workbook.py -k 'sheet_dimension or foreign or clear or formula_group or array_formula or shared_formula or spill or namespace or prefixed or test_desktop_ or test_excel_acceptance_'`,
21 тест `ruxcel-adapters`, Cargo fmt, check, Clippy с `-D warnings`,
Ruff и `python -m mypy --strict tests/e2e/installed/workbook.py`.

## Comments
