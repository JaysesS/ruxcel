# 43. Сохранить тип DATETIME для полуночи с форматом даты и времени

Type: task
Status: resolved
Blocked by: none

## What to build

Различать DATE и DATETIME для известных форматов по контракту. Нулевая дробная часть serial сама по себе не определяет тип.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Записать `date(2025, 1, 1)` и `datetime(2025, 1, 1)` с форматами по умолчанию. При чтении оба значения имеют тип DATE, хотя у второго формат `yyyy-mm-dd hh:mm:ss`.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить обычное чтение и streaming для date и datetime в полночь, эпохи 1900 и 1904.
- [x] Сохранить правила для serial 60, time-only, duration и числа вне диапазона, проверить round-trip.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При ревью [40](40-full-style-serialization.md) на `6cb74cc` подтверждено и для streaming. В книге с `datetime(2025, 1, 1)` в A1 потоковый reader возвращает DATETIME. В `xl/styles.xml` достаточно заменить пробел после `<numFmt` переводом строки или выполнить `ElementTree.tostring(ElementTree.fromstring(xml),encoding='unicode')`, чтобы поток вернул NUMBER. Проверить обе формы XML для DATE и DATETIME. Использовать разбор numFmt и xf из задач 40 и 61, где возможно.

## Answer

На `4231c42` обычный reader выбирал DATE по нулевому времени после округления.
Потоковый reader искал теги стилей строковыми операциями и терял форматы
при переводе строки или XML-префиксах. Оба reader теперь используют общий
разбор numFmt и xf и различают DATE и DATETIME в полночь по формату. Для
числовых XML-ссылок на символы кода учтено, что Calamine может вернуть число.

Проверены обе эпохи, перенос суток с округлением до микросекунд, встроенные
форматы, литералы и экранирование. Serial 60 системы 1900, время без даты,
длительности и значения вне диапазона остаются NUMBER. После сохранения
открытой книги отдельно сверены serial, formatCode и связи пакета в ZIP/XML.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли 43 проверки:

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'midnight_formats or rounds_datetime or builtin_serial_formats or keep_raw_serial or date_1904 or date_systems or out_of_range_date_serial or writes_dates_and_datetimes or semantic_format or defaults_format_semantic or direct_number_formats or style_number_format_ids or empty_number_formats'
```

Прошли Rust-тест `reads_style_parts_without_python`, cargo fmt для корня
и adapters, корневой Clippy с `-D warnings`, Ruff и mypy для scripts.
Дополнительный Clippy с `-D warnings` отдельно для adapters сообщает о трёх
исходных предупреждениях в Table и Pivot (строки 2561, 2899 и 2955
в `src/adapters/ooxml.rs` на `4231c42`).

### Проверка после ревью

На `66a2337` при сортировке Table в открытой книге формат `yyyy-mm-dd`
приводил к потере скрытого времени. Оба reader теперь сохраняют DATETIME
при ненулевом времени после округления до микросекунд, если формат содержит
дату. После сортировки по Rank в XML проверены serial `45659.25` и `45658.5`,
а после открытия и в streaming проверены 06:00 и 12:00.

Для положительного serial распознаётся первая секция формата, для нуля
системы 1904 — третья при её наличии, иначе первая. Разделители внутри
литералов пропускаются. Условия сравнения в квадратных скобках не вычисляются.
Для таких кодов сохраняется NUMBER с исходным форматом.

После пересборки и установки wheel прошли 51 E2E, Rust-тест
`reads_style_parts_without_python`, cargo fmt для корня и adapters,
корневой Clippy с `-D warnings`, Ruff и mypy для scripts.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'time_hidden_by_date_format or date_format_sections_in_1904 or midnight_formats or rounds_datetime or builtin_serial_formats or keep_raw_serial or date_1904 or date_systems or out_of_range_date_serial or writes_dates_and_datetimes or semantic_format or defaults_format_semantic or direct_number_formats or style_number_format_ids or empty_number_formats or opened_table_sort_moves_direct_styles or add_table_sorts_body'
```
