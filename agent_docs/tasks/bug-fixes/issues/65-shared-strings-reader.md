# 65. Исключить panic и потерю текста при чтении sharedStrings

Type: task
Status: claimed
Blocked by: 63

## What to build

Читать таблицу общих строк в соответствии с их фактическим порядком, сохраняя пустые строки, пробелы, CDATA и текст составных подписей. Исключить Rust panic при выходе индекса за границы. Сохранить единственный источник значений ячеек в Workbook IR и исходный пакет при редактировании.

## Проблема и воспроизведение

На `2ebccdb` через установленный Python API. В `Report!A1` записать `text='blank'`, в `B1` — `Link('https://example.com/doc#section', 'label')`. Заменить в `xl/sharedStrings.xml` первый `<si><t>blank</t></si>` на `<si/>`. При чтении B1 обычные `open_read_bytes` и `open_edit_bytes` завершаются `PanicException` в calamine из-за неверного индекса строки. На исходной книге замена `<t>label</t>` на `<t><![CDATA[A & B]]></t>` даёт пустую подпись, а замена на `<r><t>lab</t></r><r><t>el</t></r>` с префиксом SpreadsheetML через ElementTree приводит к `OSError`. Потоковый reader читает все три примера правильно. Подтверждено при ревью [63](63-hyperlink-fragment-and-label.md).

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить пустой `si`, пустой `t`, составной текст и CDATA, обычные и префиксные XML-теги. Сравнить обычное чтение, редактирование и поток с metadata и без него, пути и bytes. Проверить текст отдельной ячейки и подписи Link.
- [x] При отсутствующем или выходящем за пределы таблицы индексе не допускать panic и смещения значений. Предусмотреть контролируемый отказ для недействительного индекса, проверить ошибку открытия и сохранность исходного файла.
- [x] Проверить повторное сохранение и исходный `xl/sharedStrings.xml` независимо через ZIP/XML. Не потерять rich text и посторонние элементы в исходном пакете. Не переносить ответственность за обычное чтение ячеек из calamine в другой слой.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

На `48bad86` установленный пакет воспроизвёл `PanicException` при чтении
последней строки после `<si/>`. При самостоятельной проверке CDATA дала
пустой текст. Ячейки `t="s"` без `v` молча становились пустыми, индекс,
равный длине таблицы, вызывал panic.

## Answer

Адаптеры чтения используют общий разбор `xl/sharedStrings.xml`. Каждому
элементу `si` соответствует одна строка, включая пустую. Разбор учитывает
пространства имён, текст `si/t` и `si/r/t`, CDATA и XML-сущности.
Для пустых, составных или префиксных записей, CDATA и расширений адаптер
передаёт calamine отдельную копию таблицы с одним `t` на индекс. Простая
таблица сохраняет прямой путь чтения. Значения Workbook IR по-прежнему
даёт calamine. Патчер получает исходный пакет.

До `worksheet_range` проверяются индексы в `sheetData` по фактическому
числу строк. Недействительный или отсутствующий индекс приводит к
`OSError` при открытии и к `ValueError` при получении batch с выбранной
ячейкой. Ошибка содержит лист и адрес. Проверены пути и bytes, оба режима
metadata, отсутствие таблицы, сохранность файла при отказе и неизменность
исходной части sharedStrings при сохранении без правок, после правки
соседней ячейки и при повторном сохранении. ZIP/XML проверены независимо.

- После `bash target/ruxcel-rebuild.sh` прошли 98 тестов
  `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'shared_string or link_round_trip or shared_formula or scan_batches or worksheet_relationship or absolute_worksheet'`.
- Прошли 20 тестов `cargo test --manifest-path src/adapters/Cargo.toml --offline --locked`,
  `cargo fmt -- --check` для корня и adapters, `cargo clippy --locked --offline --all-targets -- -D warnings`
  и `ruff-check` для изменённого Python-файла.
