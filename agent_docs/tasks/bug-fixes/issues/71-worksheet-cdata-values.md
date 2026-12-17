# 71. Читать CDATA в выражениях Formula и значениях ячеек

Type: task
Status: resolved
Blocked by: 55, 65, 67

## What to build

Читать полный текст `f` и `v` независимо от разбиения XML-текста на CDATA. Подготовить вход calamine в адаптере, сохранив исходный пакет для редактирования и существующие источники полей IR. Не применять декодирование `_xNNNN_` к выражениям и числам.

## Проблема и воспроизведение

На `ad6f3ff` через установленный Python API. В `Report!A1` записать `Formula('=1+2', 3)`, в `A2` число 12. В XML заменить `<f>1+2</f>` на `<f>1<![CDATA[+]]>2</f>`, а `<v>12</v>` на `<v>1<![CDATA[2]]></v>`. `open_read_bytes` возвращает `=12` и 1, поток возвращает `=1+2` и 12. Если целиком перенести содержимое в CDATA, обычное открытие выдаёт число 3 вместо Formula и пустой TEXT вместо числа 12. Проверено при повторном ревью [55](55-spreadsheet-text-escapes.md).

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить обычное чтение, редактирование и поток на малом XLSX с целым и разделённым текстом узла, через путь и bytes. Сверить тип, выражение, cache и числа. Проверить ложное логическое значение, XML-сущности и отсутствие повторного декодирования. Учесть соседние shared strings и inline text.
- [x] Проверить сохранность оригинала при редактировании соседней ячейки и повторном сохранении, исходный XML, не потерять защиту от ошибочных индексов и результаты для shared Formula. Не вводить новый reader значений.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

Оба случая `test_read_worksheet_cdata` падали на установленной сборке до исправления. Calamine пропускал CDATA в `f` и `v`. В `src/adapters/ooxml.rs` адаптер заменяет такие секции XML-экранированным текстом в копии для чтения. Источники полей IR и исходный пакет для редактирования сохранены.

В `tests/e2e/installed/workbook.py` проверены путь и bytes для обычного открытия, редактирования и потока, включая `False`, числа, строковый и числовой cache, XML-сущности, буквальный `_x0041_`, shared strings и inline text. После правки соседней ячейки и повторного сохранения проверены связи ZIP, исходные фрагменты XML с CDATA, новое значение и выражения shared Formula. Ошибочный индекс общей строки с частью цифр в CDATA отклоняется.

После `bash target/ruxcel-rebuild.sh` оба исходных случая прошли. На CPython 3.14 выборка из 129 тестов прошла без ошибок.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'worksheet_cdata or shared_formula or shared_string or spreadsheet_text_decodes or formula_decodes or formula_cache or inline_text or open_sparse_worksheet_round_trip'
```

Прошли `cargo fmt -- --check`, `cargo check --locked --offline --manifest-path src/adapters/Cargo.toml`, корневой `cargo clippy --locked --offline --lib -- -D warnings`, hook `ruff-check` и `mypy scripts/*.py`. Вне штатной конфигурации отдельный Clippy адаптера с `-D warnings` сообщает о трёх прежних замечаниях в `ooxml.rs` на строках 2561, 2899 и 2955. Прямой вызов mypy для исключённого из проверки `workbook.py` даёт те же 29 ошибок, что на `544cf20`.

### Доработка после ревью — объединения

На `174bbd0` два теста воспроизвели потерю содержимого Formula и появление лишнего объединения при записи в соседнюю ячейку. Поиск подстрок принимал текст CDATA за `mergeCells`, `mergeCell` или место вставки. Теперь чтение и правка обходят дочерние элементы Worksheet в пространстве имён листа. Границы замены задаёт XML-парсер, новый блок создаётся с префиксом листа перед последующими элементами. Отдельно воспроизведено и исправлено смешение тегов без пространства имён с тегами листа с префиксом.

Проверены выражение и cache после двух сохранений, добавление и удаление реального объединения рядом с CDATA, порядок XML, вложенные и посторонние элементы. После пересборки прошли 175 тестов Python и 2 теста Rust.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'merge or worksheet_cdata or shared_formula or shared_string or spreadsheet_text_decodes or formula_decodes or formula_cache or inline_text or open_sparse_worksheet_round_trip or hyperlink'
cargo test --manifest-path src/adapters/Cargo.toml --locked --offline merge
```

Форматирование Rust, проверка сборки адаптера, корневой Clippy, `ruff-check` и `mypy scripts/*.py` прошли. Список замечаний mypy при отдельной проверке `workbook.py` совпал с `174bbd0`.

### Доработка после ревью — Table и Pivot

При чтении XML-подобного текста в CDATA возникали ложная ошибка связи Pivot и повторная Table. При добавлении или удалении Table патчер мог изменить Formula либо cache. Эти случаи воспроизведены до исправления. При добавлении второй Table в исходный `tableParts` без `count` также воспроизведено неверное количество ссылок.

Теперь reader и патчер обходят прямые дочерние элементы `tableParts` и `pivotTableParts` в пространстве имён листа. При правке Table патчер сохраняет соседние ссылки и считает оставшиеся и добавленные элементы. Проверены исходная CDATA в `f` и `v`, выражение и cache, наличие и отсутствие настоящего Pivot, добавление и удаление Table, повторное сохранение, связи пакета и список таблиц с префиксом и без него.

После пересборки прошли 191 тест Python и 4 теста Rust.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'worksheet_cdata or merge or pivot or table or worksheet_clear or clear_then_write or add_worksheets_preserves_source_package'
cargo test --manifest-path src/adapters/Cargo.toml --locked --offline --lib -- pivot table merge
```

Прошли `cargo fmt -- --check`, проверка сборки адаптера, корневой Clippy, `ruff-check` и `mypy scripts/*.py`. Прямой вызов mypy для `workbook.py` показал те же 29 замечаний, что на `77eb551`.
