# 37. Range.clear обходит и запоминает даже пустые координаты

Type: task
Status: resolved
Blocked by: none

## What to build

Очистка большой разреженной области удаляет данные и стили в её границах,
сохраняет соседние данные и не создаёт записи на каждую пустую позицию.

## Основание

На `6dfa5e9` очистка обходит все позиции прямоугольника. При повторном
обходе `Range.clear` запоминает каждую позицию даже для пустой новой книги. Для целого Worksheet это 1 048 576 × 16 384 = 17 179 869 184 позиции.
[Ограничение 17](17-range-fill-limit.md) относится только к `Range.fill`.
Общее требование к большим диапазонам задано в [спецификации](../spec.md).

## Безопасная проверка

Использовать маленькую разреженную книгу, несколько сохранённых значений
и Style внутри и вне диапазона. Увеличивать прямоугольник в пределах
небольшого fixture при неизменном числе данных. В узком тесте подтвердить
стоимость обработки пустых позиций на исходной версии. Полный лист для демонстрации
исчерпания памяти не запускать.

## Acceptance criteria

- [x] Устранить безусловный обход и накопление записи на каждую пустую
  координату. Предпочтителен разреженный путь без нового публичного лимита.
- [x] Учесть явные Blank, исходные и отложенные стили, Formula groups, links,
  предыдущие patches, ограничения Table и последующую запись в очищенную Cell.
- [x] Проверить новую и открытую Workbook до и после сохранения. Пустые
  позиции не требуют создания новых XML-ячеек. Не подменять очистку диапазона
  вызовом `Worksheet.clear`, который меняет layout и Tables.

## Comments

Проверка на `0505895` с доработкой [50](50-repeating-style-precedence.md) в процессе. В пустой новой Workbook `sheet.range("B1048576:C1048576").clear()` или `sheet.cell("B1048576").clear()` и затем `commit()` дают ложный `ValueError` при `insert_rows(1)`. Без очистки вставка проходит. То же после очистки единственных оформленного числа B1048576 и Link C1048576 в открытой книге. Удалённые элементы не должны ограничивать вставку. Сверить две вставки с commit, недопустимые строки, c и hyperlink в XML, отсутствие потерь в соседях. Учесть механизм удаления исходных ячеек в 50.

При диагностике [60](60-protect-table-headers-totals.md) на `dd51496` воспроизведён дефект границ. После `write_matrix('B2', [['Name', 'Sum'], ['X', 5]], table=TableSpec(name='Items', header_first_row=True, totals={'Sum':'sum'}))` и commit вызов `range('C3:C4').clear()` проходит, хотя затрагивает итоги, а `range('A2:A4').clear()` блокируется вне Table. Проверить прямоугольное пересечение, ограничение на всю строку итогов и заголовки для Range.clear и Cell.clear, неизменность значений после отказа. Учесть пересечение границы тела из [спецификации](../../excel-engine/spec.md#implementation-decisions). Для защиты от перезаписи в 60 понадобится такое же определение строк Table.

## Answer

На `a96a90e` два прохода по прямоугольнику регистрировали удаление даже
отсутствующих ячеек. Оба варианта очистки пустой последней строки приводили
к `ValueError` при вставке. Для spill 3 × 3 узкий Rust-тест получил девять
удалений при двух сохранённых значениях. Воспроизведены и ошибки границ Table.

`Range.clear` и `Cell.clear` обрабатывают сохранённые значения, кэш Formula,
стили и правки. Пересекающиеся WriteBlock материализуются по ADR 7, из
отложенных стилей вырезается очищенная область. Reader учитывает явные Blank
без стиля. Удалённые ячейки и ссылки не мешают двум вставкам с commit,
атрибуты строк сохраняются. Проверка Table защищает header, всю строку
итогов и границы тела. Проверены array, shared и spill, в том числе
сохранение стиля результата spill за пределами очистки.

Проверки на новой и открытой Workbook включают `B2:D5` и `B2:H12` с
одинаковыми данными, повторную запись, bytes round-trip и ZIP/XML. Целый
лист и измерения не запускались.

- `bash target/ruxcel-rebuild.sh`, затем `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'clear or formula_groups or styled_blank or removes_cell_hyperlink or template_shrinking_rows or template_moves_empty_last_row or overlapping or formula_cache or shared_formula or merge_keeps or hidden_row'` — 146 passed.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline operations::tests` — 12 passed.
- `cargo fmt -- --check`, `rustfmt --edition 2021 --check src/{domain/operations,adapters/patcher,adapters/ooxml}.rs`, `cargo clippy --locked --offline --all-targets -- -D warnings` и `ruff-check` прошли.

### Доработка после ревью 152bb65

На `91d4ae2` воспроизведены ошибка сборки теста адаптера E0425, остатки
`<v/>`, `<is/>` и даты `t="d"` после очистки, потеря соседней даты в
A1048576 при вставке и возврат старой ссылки с ref B2:B2 или B2:C2.

Ячейки XML без значения в IR учитываются отдельно в `OoxmlMetadata`.
Это сохраняет единственного читателя значений и исходное содержимое соседей
при вставках и повторениях Template. Типизация ISO-дат не менялась.
Для групповых ссылок хранятся оставшиеся прямоугольники. При сохранении
они используют исходную связь, которая удаляется вместе с последним участком.
Чтение остальных ячеек групповой ссылки проверяется отдельно в задаче 63.
Проверены частичная и полная очистка, запись нового значения или ссылки,
границы листа, Template и `Worksheet.clear`.

- После `bash target/ruxcel-rebuild.sh` команда `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'clear or hyperlink or link or insert_rows or template or styled_blank or formula_cache or formula_groups or shared_formula'` — 328 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --offline --locked` — 19 passed, `cargo test --manifest-path src/domain/Cargo.toml --offline --locked` — 27 passed, `cargo test --lib --offline --locked` — 6 passed.
- `cargo fmt -- --check`, `rustfmt --edition 2021 --check src/adapters/{ooxml,patcher}.rs`, `cargo clippy --locked --offline --all-targets -- -D warnings` и `ruff-check` прошли.

### Доработка после ревью e8f3942

На `2ebccdb` при повторении строк Template перенесённые пустая ячейка и
ISO-дата теряли привязки префиксов исходной строки. XML не разбирался
с ошибкой `unbound prefix`. Теперь копия сохраняет действующие объявления
пространств имён, включая префиксы вложенных тегов.

После merge и очистки якоря XML-ячейки без значения в IR мешали вставке
строк, а групповые ссылки оставались внутри бывшего merge. Успешный merge
теперь очищает метаданные на всём прямоугольнике за исключением якоря.
Проверены сохранение соседних участков ссылки и освобождение последней
строки для вставки. Результат с последней строкой проверялся через ZIP/XML.

- После `bash target/ruxcel-rebuild.sh` команда `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'clear or merge or template or hyperlink or insert_rows or grouped_link or styled_blank'` — 275 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --offline --locked` — 20 passed, `cargo test --manifest-path src/domain/Cargo.toml --offline --locked` — 27 passed, `cargo test --lib --offline --locked` — 6 passed.
- `cargo fmt -- --check`, `rustfmt --edition 2021 --check src/adapters/patcher.rs`, `cargo clippy --locked --offline --all-targets -- -D warnings` и `ruff-check` прошли.
