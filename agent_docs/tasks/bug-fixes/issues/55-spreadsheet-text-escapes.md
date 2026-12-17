# 55. Сохранить возврат каретки и буквальные коды Excel в тексте

Type: task
Status: resolved
Blocked by: 39

## What to build

Восстановить соответствие между текстом ячейки и его представлением в XLSX при обычном и потоковом чтении. Отличать экранирование SpreadsheetML от XML-сущностей и буквальных последовательностей.

## Проблема и воспроизведение

На `8805eff` через установленный Python API. Записать в A1 через `write_matrix` текст `"a\rb"`. После `to_bytes()` и `Workbook.open_read_bytes` возвращается `"a_x000D_b"`. Для буквального `"_x000D_"` результат `"_x005F_x000D_"`. Теряется исходный текст, включая CR в строках CRLF.

## Ожидаемое поведение и Acceptance criteria

- [x] Перед исправлением сравнить scalar и batch, reader и streaming, новую и открытую Workbook. Проверить XML для CR, CRLF, LF, табуляции, буквальных `_x000D_` и `_x0041_`.
- [x] Обеспечить однократное преобразование. Закрепить исходные строки после повторного сохранения и чтения без порчи обычного текста. Проверить связь заголовка Table с ячейкой, в которой есть CR.
- [x] Не декодировать вслепую произвольные атрибуты пакета и Formula. Проверить отсутствие panic на неполной последовательности.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При ревью 39 воспроизведено на исходной и актуальной сборках.
У `write_matrix("A1", [["A\x01B"], [42]], table=TableSpec(header_first_row=True, name="Sales"))`
в атрибут `name` в `xl/tables/table1.xml` попадает сырой U+0001.
Проверять разбор всех затронутых XML-частей через ElementTree. Запись
поддерживаемого текста должна давать корректный XML и те же заголовки
при чтении. Формат кодов Excel отделять от обычных XML-сущностей.

В проверке [41](41-formula-cache-writer.md) на `4847073` воспроизведено на строковом результате `Formula('=SEQUENCE(2)', 'a\x01b')`. В `<v>` записан сырой U+0001, XML отвергается ElementTree. Применить кодирование и однократное декодирование текстовых результатов Formula. Учесть `\r` и буквальные коды Excel, защищая строку выражения от преобразований.

Связанный случай из [33](33-open-edit-add-worksheet.md) на `66b3feb`. В новой Workbook добавить листы с именами `A\tB` и `A\rB`. В `xl/workbook.xml` writer сохраняет буквальные TAB и CR. После разбора через ElementTree оба имени равны `A B`. LF в новой книге уже записывается через `&#xA;`. В открытой книге патчер использует XML-ссылки `&#x9;`, `&#xD;`, `&#xA;` и сохраняет три исходных имени. Проверить обе ветки, не декодировать имена листов как текст ячеек.

Связанный случай из [63](63-hyperlink-fragment-and-label.md) на `a677834`. В новой Workbook `Link('https://example.com/doc#section','A\rB')` после сохранения даёт подпись `A_x000D_B`, а буквальная `_x0041_` становится `_x005F_x0041_`. В открытой книге при записи через патчер всё совпадает. Проверить обычное и потоковое чтение, сохранять URL как отдельное поле. Без явной подписи `Link('https://example.com/doc#_x0041_')` после записи в новую книгу даёт лишнюю подпись с `_x005F_x0041_`. Проверить и этот вариант.

При проверке текстовых значений и `Template` на `3d9a704` до сохранения строка `A\x01B\x02` превращается в `A{{B}}` после render без placeholder и при интерполяции `item {{ root.s }}` со значением `s='A\x01B\x02'`. Одиночный `{{ root.s }}` возвращает обе исходные кодовые точки. Причина в замене экранированных скобок на U+0001 и U+0002. Проверить точное сохранение этих символов и отдельно обычных `{{{{` и `}}}}` при рендеринге и повторном открытии.

Связанный случай из повторной проверки [68](68-template-missing-values.md) на `62670c3`. Предварительная замена всех `}}}}` пересекается с концом placeholder. В `text='{{ root.x }}' + '}}}}' + '{{ root.y }}'` при `x=None`, `y=7` ожидается `'}}7'`, но в обоих режимах возникает `Template: missing path`. При устранении конфликта маркеров с U+0001 и U+0002 проверить соседство экранированных закрывающих и открывающих скобок с подстановками, в том числе при повторном открытии.

## Answer

На `82020fa` после scalar и batch записи новой Workbook оба reader возвращали
коды из sharedStrings. В открытой книге патчер сохранял сырой CR в inlineStr,
который ElementTree нормализовал в LF. U+0001 нарушал XML заголовка Table
и строкового cache Formula. В новой книге строка `_x0😀` вызывала panic
rust_xlsxwriter при сохранении текста, заголовка и подписи Link.

В OOXML-адаптере коды SpreadsheetML обрабатываются один раз для текста ячеек,
подписей Link, заголовков Table и строкового cache Formula. Выражения, URL
и имена листов не декодируются как текст ячеек. Для имён листов сохранены
XML-ссылки на TAB, CR и LF. Проблемные для writer строки с неполным кодом
внутри UTF-8 и U+FFFE/U+FFFF записываются через inlineStr. Template разбирает
скобки только в исходном тексте без маркеров U+0001 и U+0002.

Проверки на пересобранном wheel CPython 3.14 включали повторное сохранение,
чтение из bytes, streaming, сверку ZIP/XML и обычные и экранированные скобки
рядом с подстановками. Отдельно проверены 34 сочетания текста в обоих режимах
и cache `Formula('=SEQUENCE(2)', 'a\x01b')`.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'spreadsheet_text or link_round_trip or worksheet_names_preserve_xml or empty_text or empty_and_missing_labels or distinct_xml_headers or direct_styles_on_table_header or formula_cache or dynamic_formula or template_distinguishes_escaped or template_rejects_unescaped or template_repeating_rows_keep_literal or template_renders_only_original or template_adjacent_missing or template_interpolates_multiple or template_missing_scalar or template_renders_scalar or open_edit_add_worksheets_preserves_source or shared_string or reads_inline_text'` — 164 passed.
- `cargo test --offline --locked --manifest-path src/adapters/Cargo.toml ooxml::` — 16 passed.
- Форматирование Rust в корне и adapters, корневой Clippy с `-D warnings`,
  pre-commit ruff-check и mypy для двух scripts прошли.
- Отдельный Clippy adapters с `-D warnings` не проходит из-за существующих
  `type_complexity` и двух `useless_conversion` в `ooxml.rs`
  (на `82020fa` строки 2523, 2857, 2913). Эти строки не менялись.

### После ревью 5cb0d13

На `68bd773` подтверждены некорректный XML итогов с U+FFFE и U+FFFF и
совпадение ссылок SUBTOTAL для заголовков с CR или U+0001 и их буквальных
кодов. В новой книге формула итога для заголовка с CR или недопустимым
XML-символом использует A1-диапазон данных своего столбца. Обычные заголовки
сохраняют структурные ссылки. Проверены XML и streaming до и после повторного
сохранения, в том числе для одной строки данных и для таблицы с началом в B3.

Shared и inline strings теперь декодируются по отдельным `t` после объединения
текста и CDATA. Разделённые между двумя runs части `_x0041_` остаются текстом.
Нормализация выполняется только для входа calamine. Тест проверяет, что после
редактирования соседней ячейки исходная разметка осталась в пакете.

В выражениях Formula возврат каретки сохраняется через `&#xD;`, включая
соседство с буквальными кодами, LF и префиксом динамической функции.
Сохранение выражения с U+0001, U+FFFE или U+FFFF завершается `ValueError`
с операцией, листом и адресом. Целевой файл остаётся прежним. Книгу можно
сохранить после исправления ячейки.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'spreadsheet_text or shared_string or reads_inline_text or rich_link or cdata or removes_explicit_blank_cells or formula_cache or formula_rejects_invalid_xml or dynamic_formula or table_header or table_writes_all_totals or distinct_xml_headers or internal_link or link_round_trip or empty_text or empty_and_missing_labels or template_distinguishes_escaped or worksheet_names_preserve_xml or shared_formula or preserves_dependent_array_formula'` — 221 passed.
- `cargo test --offline --locked --manifest-path src/adapters/Cargo.toml ooxml::` — 16 passed.
- Rustfmt, корневой Clippy, pre-commit ruff-check и mypy scripts прошли.
  Отдельный Clippy adapters с `-D warnings` по-прежнему сообщает только три
  указанных выше замечания.
