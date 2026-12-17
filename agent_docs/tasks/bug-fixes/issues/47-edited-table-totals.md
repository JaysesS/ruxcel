# 47. Записать формулы итогов Table в открытой Workbook

Type: task
Status: resolved
Blocked by: none

## What to build

Сохранять согласованные итоги в ячейках и метаданных таблицы без изменения соседних данных, как при создании XLSX.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Открыть книгу через `open_edit_bytes` и создать на заполненном листе Excel Table с `totals`. У сохранённой Table диапазон и `spec.totals` есть, но отсутствуют ячейка с SUBTOTAL и `totalsRowCount`. В `autoFilter` попадает и строка итогов.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить создание Table в открытой книге, добавление, изменение и удаление totals через `apply_spec`, отсутствие устаревших формул.
- [x] Проверить XML, границы filter и Table, сохранность данных, повторное сохранение и открытие для всех поддержанных функций.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Смежное наблюдение из ревью [41](41-formula-cache-writer.md) на `4847073`. После `write_matrix('A1', [['Sum'], [5]], table=TableSpec(header_first_row=True, totals={'Sum':'sum'}))` writer новой книги создаёт A3 с `SUBTOTAL` и `<v>0</v>`. Чтение возвращает `0.0` при отсутствии вычисленного результата. В открытой книге A3 отсутствует. При генерации итогов сверить обе ветки и не подставлять вымышленный результат Formula. Не реализовывать пересчёт формул.

## Answer

На `981ab75` обе Workbook до и после `commit()` возвращали пустые ячейки
итогов. Только writer новой книги создавал `SUBTOTAL` при сохранении.
После удаления итогов в открытой книге исходная Formula оставалась на листе.

Теперь создание Table и `apply_spec` записывают Formula в Workbook IR без
вычисления и вымышленного cache. Удаление прежних итогов сохраняет прямой
Style и соседние значения. Если строка итогов становится частью body, её
прежняя Formula не попадает в ключи сортировки. Обе ветки используют одну
генерацию структурированных ссылок, включая экранирование `@#[']`. Для CR,
недопустимых в XML символов и имён вида `FILTER(X)` используется диапазон A1
по body, чтобы сохранить точный столбец и избежать ложной array Formula.
Патчер согласует `totalsRowCount`, `totalsRowShown` и границу `autoFilter`.

Проверки на пересобранном wheel CPython 3.14

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'totals or subtotal'` — 74 passed. Проверены пять функций, `add_table`, `write_matrix`, смена и перенос итогов, отключение и повторное включение в одной сессии, cache, Style, состояние до и после commit, повторное сохранение, чтение и ZIP/XML.
- Та же команда с `-k 'table or sort or pivot or formula_cache'` — 245 passed.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline formulas` — 10 passed. `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline writes_and_updates_table_xml` — 1 passed.
- Прошли `cargo fmt -- --check`, `rustfmt --check` для изменённых Rust-файлов, `cargo clippy --locked --offline --all-targets -- -D warnings`, `ruff-check` и `mypy scripts/*.py`.

Пересчёт в desktop Excel не проверялся. Поведение Table без строк данных
остаётся в [53](53-table-without-body.md).

### Доработка после ревью 8db6d55 — XML Table

При одинарных кавычках, пробелах у `=` или переносе после имени элемента
reader терял Table или функцию итогов. Патчер дублировал атрибуты или
`autoFilter`, а при удалении итогов могла остаться прежняя Formula.

Теперь reader и патчер находят одни и те же элементы через `NsReader`
с учётом пространства имён и вложенности. Патчер обновляет атрибуты
элементов, сохраняет `sortState` и добавляет отсутствующий фильтр
с префиксом Table. При прежней ширине Table сохраняются исходные ID,
прочие атрибуты и дочерние элементы столбцов. При изменении ширины
список столбцов создаётся заново. Работа с DXF относится к [64](64-preserve-table-column-formats.md).

На пересобранном wheel CPython 3.14 прошли проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'table_totals_read_xml_attributes or table_totals_patch or table_totals_keep_unnamed_style_flags'` — 11 passed, включая повторную запись, чтение и независимую проверку ZIP/XML.
- Та же команда с `-k 'table or sort or pivot or formula_cache'` — 268 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline writes_and_updates_table_xml` — 1 passed. Прошли `cargo fmt -- --check`, `rustfmt --check` изменённых файлов, `cargo clippy --locked --offline --all-targets -- -D warnings`, `ruff-check` и `mypy scripts/*.py`.
- Дополнительно через Python API проверена сохранность `id`, `dataDxfId` и `calculatedColumnFormula` при удалении итогов в обоих пространствах имён SpreadsheetML.

### Доработка после ревью 8db6d55 — исходные Formula и cache

На `18c0705` смена только стиля или функции соседнего столбца заменяла
`SUBTOTAL(109,Sales[Amount])` и `SUBTOTAL(109,A2:A2)` на
`SUBTOTAL(109,[Amount])` и удаляла исходный cache.

Теперь при прежних имени и диапазоне Table, заголовке и функции данного
столбца `apply_spec` сохраняет его исходную Formula и cache. Если Formula
отсутствует или параметры итога изменились, создаётся Formula без cache.

Проверки на пересобранном wheel CPython 3.14

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'apply_spec_preserves_unchanged_table_totals or apply_spec_regenerates_missing_table_total'` — 7 passed. Проверены обе формы ссылки, смена стиля, заголовка или функции второго столбца, восстановление отсутствующей Formula, повторная запись и ZIP/XML.
- Та же команда с `-k 'table or sort or pivot or formula_cache'` — 275 passed, включая проверку занятости строки итогов. Прошли `cargo fmt -- --check`, `rustfmt --check`, `cargo clippy --locked --offline --all-targets -- -D warnings`, `ruff-check` и `mypy scripts/*.py`.

### Доработка после ревью 50a4883 — UTF-8 BOM в XML Table

На `35402fa` при удалении итогов `NsReader` отсчитывал позиции после BOM,
а патчер применял их к XML вместе с BOM. Это повреждало XML, приводило
к `PanicException` на заголовке `三` или к ошибке записи без XML-декларации.
Теперь перед правкой Table используется `xml_for_patch`, а при записи части
восстанавливается исходный BOM. Последний срез XML проверяет границы UTF-8.

Проверки на пересобранном wheel CPython 3.14

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k table_totals_patch_utf8_bom` — 4 passed. Проверены удаление и повторное добавление итогов после открытия, заголовки ASCII и `三`, XML с декларацией и без неё, сохранность BOM и чтение XLSX.
- Та же команда с `-k 'table or sort or pivot or formula_cache or utf8_bom'` — 284 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline writes_and_updates_table_xml` — 1 passed. Прошли `cargo fmt -- --check`, `rustfmt --check` изменённых файлов, `cargo clippy --locked --offline --all-targets -- -D warnings`, `ruff-check` и `mypy scripts/*.py`.
