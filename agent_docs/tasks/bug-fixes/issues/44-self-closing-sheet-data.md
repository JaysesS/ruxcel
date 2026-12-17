# 44. Записать данные в пустой лист открытой Workbook

Type: task
Status: resolved
Blocked by: 48

## What to build

Редактирование корректного пустого Worksheet поддерживает те же записи, что и лист с развёрнутым XML.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Создать Workbook с пустым листом, открыть через `open_edit_bytes`, записать число в A1 и вызвать `to_bytes`. Для `<sheetData/>` возникает `RuntimeError: missing sheet data`.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить `<sheetData/>` и `<sheetData></sheetData>`, первую запись, повторные сохранения и повторное открытие.
- [x] Проверить сохранность layout, Style, связей и данных другого листа. Контроль без изменений не должен терять исходные объекты.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Из ревью [38](38-insert-source-style.md) на `2b8bf17`. В Report с A1 и A2 в разных стилях при префиксе пространства имён SpreadsheetML только у `sheetData` после `insert_rows(2, format_from="above")` недостающую ячейку A2 нельзя сохранить. При префиксе только у `row` порядок строк в XML становится 1, 3, 2. Проверить создание отсутствующих строк и ячеек в пустом и непустом листе при разных префиксах, порядке атрибутов, сортировке адресов и полном QName. При высотах 21 и 32 достаточно переместить атрибут `r` в конец обоих открывающих тегов row, чтобы после вставки `patch_layout` породил строки 1, 1, 2, 3, 3. Проверить обе высоты, дубли строк и ячеек.

Из ревью `4843fbe`. Проверить Link и clear с последующей записью при
префиксе у Worksheet, сохранение атрибутов cols и row, неявный номер
строки и положение ячеек перед extLst. Приёмка зависит от [48](48-edited-freeze-panes.md),
где проверяется изменение pane при совпадающих координатах split.

## Answer

На `648aa3b` воспроизведены отказ первой записи, порядок строк 1, 3, 2,
дубли 1, 1, 2, 3, 3, пропуск высоты и Style у префиксных элементов.
Строковый поиск требовал закрывающий тег и конкретное расположение `r`.
Reader и патчер теперь распознают элементы Worksheet по пространству имён
и локальному имени. Для значений и высот используется общая вставка строки.
Патчер сохраняет QName при раскрытии пустого элемента, расставляет ячейки
по номеру колонки, сохраняет атрибуты неизменённого pane и пропускает
одноимённые элементы расширений.

В установленном пакете CPython 3.14 после `bash target/ruxcel-rebuild.sh`
команда `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'open_edit or layout or prefixed or freeze_panes or shared_formula'`
дала 118 passed. Из них 10 новых вариантов проверяют публичный API,
повторные сохранения, открытие, XML и связи ZIP.
`cargo test --manifest-path src/adapters/Cargo.toml --locked --offline --lib -- layout zero_row reads_style_parts`
дал 3 passed, включая защиту `parse_layout` от переполнения при `r="0"`.
Пройдены cargo fmt и cargo clippy корневого crate.

При добавлении `or direct_style` в выборку 120 passed и прежний отказ
проверки Arial в `test_worksheet_round_trips_full_direct_style_and_formula_cache`,
подтверждённый также на `9195508`. Прямой запуск mypy для всего workbook.py
показал те же 10 ошибок, что в `648aa3b`, вне новых тестов.

### Доработка после ревью 4843fbe

На `dec6325` воспроизведены замечания по первой записи Link, очистке
при префиксе Worksheet, потере style, hidden и customHeight, неявным
номерам строк и порядку extLst. Новый Link получает объявление пространства
имён для r:id. Контейнер hyperlinks вставляется до pageMargins и последующих
элементов. Очистка оставляет исходный QName sheetData. Неизменённые ширины
колонок и высоты строк сохраняют исходные атрибуты. При отсутствии r
чтение, вставка и сдвиг определяют номер по предыдущей строке. Новая
ячейка вставляется до расширений строки.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'open_edit or layout or prefixed or freeze_panes or shared_formula or hyperlink'`
дал 129 passed, включая 11 дополнительных вариантов.
`cargo test --manifest-path src/adapters/Cargo.toml --locked --offline --lib -- layout zero_row reads_style_parts hyperlinks`
дал 4 passed. Проверки cargo fmt и cargo clippy прошли. Прямой запуск mypy
для workbook.py до и после доработки показал по 10 прежних ошибок.
Приёмка изменения pane остаётся в [48](48-edited-freeze-panes.md).

### Доработка после ревью 86d8bdc

На `da98b5f` у Worksheet с префиксом после `clear()` оставались cols,
hyperlinks и связь со старым URL. Даже без префикса в .rels оставался
старый URL. Чтение ширины A и сохранение новой ширины B после очистки
также зависели от префикса. Чтение, очистка и запись колонок теперь
учитывают пространство имён. Патчер удаляет связи по идентификаторам
исходных hyperlink, сохраняя новую ссылку, соседнюю связь с изображением
и ссылки другого листа. Проверены XML листа и .rels, повторная запись
и чтение через установленный API.

После пересборки с изменениями [48](48-edited-freeze-panes.md) из `facc0fa`
команда `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'open_edit or layout or prefixed or freeze_panes or shared_formula or hyperlink or column_width'`
дала 160 passed. Повторены 4 Rust-теста из предыдущей проверки, cargo fmt
и cargo clippy. У mypy те же 10 ошибок вне правок, что на `da98b5f`.

### Доработка после ревью 47b58ec

На `1269513` воспроизведены повреждение .rels с парным тегом Relationship,
потеря ссылки при одинарных кавычках у Id, ошибки при префиксе и предельном
номере rId. Чтение и очистка учитывают QName и границы всего элемента.
Для новой связи выбирается свободный Id. Проверены сохранность связи
с изображением, ссылки другого листа и чтение новой ссылки после очистки.

Изменение ширины B теряло hidden и style у A. Теперь патчер меняет только
нужную колонку, при необходимости разделяя исходный диапазон. Проверены
соседняя колонка и изменение внутри A:D по XML и после повторного открытия.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'open_edit or layout or prefixed or freeze_panes or shared_formula or hyperlink or column_width or pivot or delete_table'`
дал 174 passed. Команда `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline --lib -- layout zero_row reads_style_parts hyperlinks relationship`
дала 5 passed. Прошли cargo fmt и cargo clippy корневого crate с `-D warnings`.
У mypy те же 10 ошибок в workbook.py вне доработки.

### Доработка после ревью 723c4ed

На `e247f31` восемь проверок воспроизвели возврат старого Link после
`Cell.clear()` или записи числа и повреждение XML при парном hyperlink.
Удаление учитывает QName и полный диапазон элемента. Вместе с последней
ссылкой исчезает контейнер hyperlinks. Старый Id удаляется из .rels, только
если на итоговом листе его больше не используют. Когда .rels расположен
в ZIP раньше листа, при записи эти две части меняются местами.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'open_edit or layout or prefixed or freeze_panes or shared_formula or hyperlink or column_width or pivot or delete_table or link or template_shrinking_rows or opened_template_repeats'`
дал 191 passed, включая девять новых вариантов с проверкой XML, ссылок
соседних ячеек и общего Id. Дополнительно проверены два сохранения после
вставки строки и удаления двух из трёх ссылок для обоих вариантов записи.
`cargo test --manifest-path src/adapters/Cargo.toml --locked --offline --lib -- hyperlinks relationship`
дал 2 passed. Прошли cargo fmt и cargo clippy корневого crate с `-D warnings`.
У mypy те же 10 ошибок в workbook.py, что на `e247f31`.
