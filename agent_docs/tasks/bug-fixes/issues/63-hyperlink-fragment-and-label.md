# 63. Читать полный URL с фрагментом и подпись Link

Type: task
Status: resolved
Blocked by: 44

## What to build

Сохранять полный внешний URL, фрагмент и отличающуюся от URL подпись при чтении `Link`. Использовать одинаковое разрешение ссылок в обычной и потоковой ветвях без построения Workbook IR в потоке. Сохранить принятую интерпретацию location без связи для внутренних переходов.

## Проблема и воспроизведение

На `0d9790f` через установленный Python API. В новой Workbook записать в `Report!A1` значение `Link('https://example.com/doc?id=1&x=2#section', 'label')`. В XML writer записывает URL до `#` в Target связи, а `section` в `hyperlink/@location`. После `to_bytes()` обычное чтение, редактирование и поток с `metadata=True` возвращают `section` вместо URL. `BatchCell.link.display_text` возвращает `None`. При записи через патчер Target содержит весь URL и пропадает только подпись в потоке.

## Ожидаемое поведение и Acceptance criteria

- [x] Сверить `cell.value`, `link.url` и `link.display_text` для новой и изменённой книги, `open_read`, `open_edit` и потока по path и bytes. С `metadata=False` читается отображаемый текст.
- [x] Проверить отдельные Target и location, полный URL с `#` в Target, обычный URL без фрагмента, `&`, подпись и её отсутствие, исходную внутреннюю ссылку только с location. Не дублировать `#`. Сохранить перенос ссылок при вставке строк.
- [x] Проверить ZIP/XML и повторное сохранение. Учитывать префиксы SpreadsheetML и relationship ID как в [44](44-self-closing-sheet-data.md). Не вводить новый публичный синтаксис Link.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке до исправления обе ветви чтения выбирали `location`
вместо URL. В потоке подпись всегда была `None`, а при смене префикса
SpreadsheetML или атрибута ID ячейка оставалась TEXT.

Теперь общий разбор дополняет Target фрагментом один раз. Внутренний
`location` без связи сохраняется как есть. Подпись берётся из текста ячейки,
если он отличается от URL. При `metadata=True` поток читает имена и ID
с учётом пространств имён через буферизованный XML reader без Workbook IR.
В диапазоне `A1:B1` проверены обе подписи в обычном и потоковом чтении.

Writer новой книги удалял пустой фрагмент, делая `doc#` и `doc` неразличимыми.
При финализации пакета завершающий `#` восстанавливается по исходной ячейке
и ID связи. Для чужого XLSX без такой информации символ не добавляется.

После пересборки через `bash target/ruxcel-rebuild.sh` на CPython 3.14
прошли 15 новых случаев и исходное воспроизведение. Проверены оба входа,
режимы metadata, вставка строк, повторное сохранение и ZIP/XML. Общая выборка
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'link or scan_batches or opened_template_repeats_rows_in_package'`
дала 56 passed, включая новые случаи. Успешны `cargo fmt --manifest-path src/adapters/Cargo.toml -- --check`,
`cargo check --manifest-path src/adapters/Cargo.toml --locked --offline --lib`,
`ruff-check` и `mypy scripts/*.py` (2 файла).

### После ревью a677834

На `c922f5b` воспроизведены потеря второй подписи при обычном чтении диапазона
и ошибка индекса shared string при смене префикса. В потоке проверены оба режима
metadata, обычные и составные подписи, пробелы, CDATA и пустой элемент `si`.
Учитывается текст только из `si/t` и `si/r/t`.

Обычное чтение использует URL и сохранившиеся части диапазона из метаданных
открытого XLSX. Поток хранит границы ссылки и разрешает её в выбранных
координатах, включая строки без записи в sheetData. На `B2:D4` Rust-тест
зафиксировал одну запись вместо девяти. Ссылка `E2:G4` правее выбранной
колонки D пропущена. Проверены очистка и перезапись с сохранением соседей,
вставка строк, неподходящий accessor Formula, значения до и после явного commit.

После пересборки прошли 172 проверки
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'link or scan_batches or opened_template_repeats_rows_in_package or shared_string or sparse or clear_last_row or formula'`
и все 20 тестов `cargo test --manifest-path src/adapters/Cargo.toml --offline --locked`.
Прошли cargo fmt корня и adapters, Ruff и mypy для scripts.
`cargo clippy --manifest-path src/adapters/Cargo.toml --locked --offline --all-targets`
завершился с четырьмя прежними предупреждениями вне изменений.
Пустая подпись при записи новой книги относится к [42](42-empty-text-round-trip.md),
управляющие символы и буквальные коды Excel — к [55](55-spreadsheet-text-escapes.md).
