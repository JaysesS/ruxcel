# 33. Новый Worksheet в открытой Workbook не попадает в XLSX

Type: task
Status: resolved
Blocked by: none

## What to build

Пользователь добавляет лист в открытую Workbook и после сохранения видит
его рядом с исходными листами без потери объектов пакета.

## Воспроизведение

Открыть через `open_edit_bytes` XLSX с одним листом. Добавить `Extra`,
записать A1 и сохранить. Ожидаются оба листа и сохранность исходных данных.

На `6dfa5e9` добавление обновляет имена в IR, а патчер ищет все имена
в исходном ZIP. Для Extra ожидается ошибка поиска worksheet part. Проверка
с FakeCodec не проходит через OOXML. Сначала подтвердить проблему при
сохранении в bytes с повторным открытием.

## Acceptance criteria

- [x] Создать новый part с уникальными идентификаторами и зарегистрировать
  его в Workbook, relationships и content types по [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md).
- [x] Проверить пустой и заполненный лист, нестандартные имена исходных
  parts, повторное сохранение и повторное открытие через path и bytes.
- [x] Исходные листы, общие стили, Pivot и sortState сохранены. Дубликат
  имени отклоняется до изменений.

## Comments

На сборке `6c94101` воспроизведено через установленный API. Новая книга допускает пару `Лист` и `лист` или имя с апострофом в начале либо конце. Ошибка возникает только в `to_bytes()` как RuntimeError. По [контракту](../../excel-engine/spec.md#implementation-decisions) проверять при добавлении до изменения Workbook в новой и открытой книге. Сохранить валидность внутреннего апострофа в `O'Brien` и разных имён `Straße` и `Strasse`, которые вместе проходят сохранение. Отдельно проверять дубликат ASCII без учёта регистра.

## Answer

На `11c3f87` первая запись в `Extra` завершалась `ValueError`, а сохранение
даже пустого нового листа — `RuntimeError` с сообщением
`scan_batches: worksheet not found: Extra`. Загрузчик групп Formula и патчер
искали в исходном ZIP все листы текущей Workbook.

OOXML metadata сохраняет исходные пути, sheetId и вид пространства имён.
Патчер выделяет свободные пути и идентификаторы, дописывает листы в
`workbook.xml`, его relationships и `[Content_Types].xml`. Новый part проходит
общую обработку ячеек. Загрузка групп Formula и чтение исходных Pivot и Table
используют только исходные parts.

`add_worksheet` до изменения новой и открытой книги отклоняет дубликаты с
учётом Unicode lowercasing, крайние апострофы и недопустимые в XML 1.0 символы.
Отдельно проверены `Straße`, `Strasse`, `O'Brien`, сохранение TAB, LF и CR в
имени добавленного в открытую книгу листа. Для новой Workbook writer по-прежнему
записывает TAB и CR буквально, и ElementTree заменяет их пробелами. Это
отдельное расхождение передано координатору.

После пересборки и установки wheel через `bash target/ruxcel-rebuild.sh`
прошли 82 проверки, включая 26 новых случаев. Они покрывают path и bytes,
повторный save, пустой и заполненный листы, нестандартные пути, Strict OOXML,
исходные идентификаторы, стили, Pivot, sortState и независимую проверку ZIP/XML.

```bash
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'add_worksheet or worksheet_relationship or worksheet_identity or renamed_worksheet or pivot or empty_sheet or adds_excel_table or formula_groups or direct_style'
cargo test --manifest-path src/domain/Cargo.toml --locked --offline rejects_invalid_or_duplicate_worksheet_names
cargo test --manifest-path src/application/Cargo.toml --locked --offline create_edit_open_and_save_use_ports
cargo test --manifest-path src/adapters/Cargo.toml --locked --offline -- patches_opened_workbook_without_python reads_xlsx_into_domain_without_python reads_pivot_metadata_without_python edits_relationship_attributes_and_parts
```

Прошли 6 Rust-тестов, rustfmt, ruff-check и `mypy scripts/*.py`. Прямой
запуск mypy на `workbook.py` показал те же 10 ошибок, что и на `11c3f87`.
Desktop Excel не проверялся.

### Доработка после ревью `66b3feb`

На `73e73b5` воспроизведены нарушения корректности XML и регистрации частей.
Патчер вычисляет XML-смещения без UTF-8 BOM и восстанавливает его при записи.
Проверены пять частей пакета, включая исходный Worksheet и его relationships.
Новые Link и Table в Strict OOXML получают пространства имён открытой Workbook.
Для нового файла relationships без общего MIME-типа добавляется `Override`.

Патчер отклоняет конфликт новых путей Worksheet, его relationships и Table
с исходными `Override` или внутренними targets Workbook. Шесть сценариев
проверяют сообщение об ошибке и сохранность исходного файла после отказа.
Для этих ошибок тест `test_open_edit_add_worksheet_rejects_dangling_reference`
пока проверяет `RuntimeError`. Перевод в `OSError` на границе Python передан в B34.

На пересобранном wheel прошли 116 E2E и 5 Rust-тестов. Прошли rustfmt,
ruff-check и `mypy scripts/*.py`. Отдельная проверка `workbook.py` показала те же
10 ошибок mypy, что и на `73e73b5`. Desktop Excel не проверялся.

```bash
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'add_worksheet or worksheet_relationship or worksheet_identity or renamed_worksheet or pivot or empty_sheet or hyperlink or open_edit_adds_excel_table or excel_table_delete or root_worksheet or excel_table_round_trip or direct_style'
cargo test --manifest-path src/adapters/Cargo.toml --locked --offline -- patches_opened_workbook_without_python writes_and_updates_table_xml reads_xlsx_into_domain_without_python reads_pivot_metadata_without_python edits_relationship_attributes_and_parts
```

### Доработка после ревью `2a3c4b3`

На `a497008` воспроизведены ложный конфликт с `xl/tables/TABLE1.xml` и
повторный ID таблицы при пути `xl/Tables/custom.xml` или записи `id='&#49;'`.
Теперь патчер резервирует пути без учёта регистра ASCII, находит исходные
таблицы по связям Worksheet и читает их ID из атрибута XML.

Шесть новых случаев воспроизвели присвоение новой части чужой внутренней
связи из `_rels/.rels` или relationships исходного Worksheet. Патчер сверяет
внутренние ссылки с новыми путями относительно каталога владельца связи.
Внешняя ссылка с совпадающим путём сохранена. Все 12 случаев в
`test_open_edit_add_worksheet_rejects_dangling_reference` проверяют отказ
`to_bytes` и `save` без изменения файла. Тип ошибки до B34 остаётся `RuntimeError`.

После пересборки wheel повторены команды предыдущего раздела. Прошли
126 E2E и 5 Rust-тестов, rustfmt, ruff-check и `mypy scripts/*.py`.
Отдельная проверка `workbook.py` показала те же 10 ошибок mypy, что и
на `a497008`. Desktop Excel не проверялся.

### Доработка после ревью `f0977c1`

На `9255424` четыре теста воспроизвели ошибку чтения `_rels/.rels` как
UTF-8 при добавлении листа. Проверка связей теперь распознаёт UTF-16 LE и BE
по BOM. В обоих случаях неизменяемая часть сохраняется побайтно, а конфликт
внутреннего Target с новым листом отклоняется. Поддержка UTF-16 ограничена
чтением для проверки связей. В B34 для двух случаев
`test_open_edit_add_worksheet_rejects_dangling_utf16_relationship`
нужно заменить временный `RuntimeError` на `OSError`.

После пересборки wheel повторены команды из раздела про ревью `66b3feb`.
Прошли 130 E2E и 5 Rust-тестов, rustfmt, ruff-check и `mypy scripts/*.py`.
Отдельная проверка `workbook.py` показала те же 10 ошибок mypy, что и на
`9255424`. Desktop Excel не проверялся.
