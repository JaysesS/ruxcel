# 70. Сохранять внутренние Link при создании Workbook

Type: task
Status: resolved
Blocked by: 42, 63

## What to build

Сохранить поддерживаемую форму [внутреннего Link](../../../CONTEXT.md) и отображаемый текст при обеих ветвях сохранения. Согласовать обработку новой книги с чтением существующих ссылок. Не вводить новый синтаксис и не менять исходные `location` без `#`.

## Проблема и воспроизведение

На `183a0dd` через установленный Python API. Записать в `Report!A1` цель, в B2 — `Link('#Report!A1', 'jump')`. В новой Workbook вызов `to_bytes()` заканчивается `ValueError: Unknown/unsupported url type`. В открытой Workbook патчер успешно записывает тот же `Link` через `location` без внешнего relationship. Подтверждено в ревью [42](42-empty-text-round-trip.md). Пример согласованной формы `#Report!B2` уже есть в `test_workbook_save_preserves_unchanged_source_text`.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить `#Report!A1`, ссылку на другой лист с пробелами и кавычками в имени, подпись, отсутствие подписи и пустую подпись. Сравнить новую и открытую Workbook, commit и повторное открытие, обычное и потоковое чтение в обоих режимах metadata.
- [x] Сверить XML ячейки, `location`, отсутствие лишнего внешнего relationship и сохранность соседних внешних URL с фрагментом. Проверить явные стили, повторное сохранение и замену обычным значением. Не выдавать XML-проверку за ручной переход в Excel.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

В новой Workbook `rust_xlsxwriter` отклонял `#Report!A1` как неизвестный тип URL. Адаптер передаёт writer-у внутреннюю ссылку через его префикс `internal:` и сохраняет исходный адрес с `#` в `location`. Подпись хранится в ячейке, как у патчера. Лишний атрибут `display` подменял пустую подпись адресом и мог содержать недопустимые в XML управляющие символы. Чтение исходных `location` без `#` и публичный API не менялись.

На установленной сборке до исправления один тест воспроизвёл `ValueError`, второй прошёл на открытой книге. После поддержки адреса расширенная проверка обнаружила два расхождения в `display`. После пересборки через `bash target/ruxcel-rebuild.sh` все 12 новых проверок прошли. Сверены обе ветви, bytes до и после `commit()`, повторное сохранение, обычное чтение и оба режима streaming, ZIP/XML, стили, экранирование подписей, соседняя внешняя ссылка и замена ссылки текстом.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'link or workbook_save_preserves_unchanged_source_text or workbook_save_cell_length_limits or workbook_save_invalid_cell_preserves_target or worksheet_round_trips_spreadsheet_text' --tb=short
```

Прошли 118 тестов. Отдельно проверены два последовательных `save(path)` для каждой ветви с несколькими внутренними ссылками, двойными кавычками в имени листа и соседним URL. Переход в desktop Excel вручную не проверялся.

Прошли Ruff, строгий mypy для новых тестов с их вспомогательными функциями, `cargo check --locked --lib --offline`, `cargo clippy --locked --offline --all-targets -- -D warnings`, `cargo fmt -- --check` и `cargo fmt --manifest-path src/adapters/Cargo.toml -- --check`. Общий `cargo fmt --all -- --check` показывает расхождения в незатронутом `src/application/workbook_service.rs`.

### После ревью 68bd773

Подтверждены две ошибки. Символы U+0000, U+0001, U+FFFE и U+FFFF в конце внутреннего адреса давали нечитаемый XML в обеих ветвях. Префикс `internal:` сокращал доступную длину адреса новой книги на девять символов, а патчер пропускал превышение лимита.

Для обеих ветвей лимит B34 применяется ко всему `location` в 2 080 символов, включая `#`. Writer резервирует ссылку с коротким адресом, затем адаптер записывает исходный `location` из Workbook IR. Валидация до сериализации отклоняет запрещённые в XML символы адреса и превышение длины с `ValueError` и координатой ячейки. В открытой книге проверяются только изменённые значения. Правила внешних URL и экранирования подписи сохранены.

До исправлений 24 проверки не получили отказ для недопустимых символов, 5 обнаружили расхождение на границе длины. После двух пересборок прошли 154 теста, включая одиночную и batch-запись, оба метода сохранения, неизменность файла при отказе, добавленный лист и допустимые табуляцию, CR и LF. Повторно прошли Ruff, строгий mypy по изменённым тестам, Cargo check, Clippy и форматирование корневого crate и адаптера.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'link or workbook_save_preserves_unchanged_source_text or workbook_save_cell_length_limits or workbook_save_invalid_cell_preserves_target or worksheet_round_trips_spreadsheet_text or formula_rejects_invalid_xml_characters_on_save' --tb=short
```

Отдельно проверены адреса длиной 2 071, 2 072 и 2 080 символов с управляющими символами в подписи. Исходная ссылка длиной 2 081 символ сохранилась после записи в соседнюю ячейку.
