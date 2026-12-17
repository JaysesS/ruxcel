# 46. Разрешать абсолютные пути Worksheet в relationships

Type: task
Status: resolved
Blocked by: none

## What to build

Разрешать абсолютный URI от корня пакета, относительный от каталога исходного part. Сохранение должно менять нужный лист без дублирования путей и потери объектов.

## Проблема и воспроизведение

На `500ba41` через установленный Python API. В книге Sales c числом 24 в B2 заменить значение `Target="worksheets/sheet1.xml"` в `xl/_rels/workbook.xml.rels` на `Target="/xl/worksheets/sheet1.xml"`. `Workbook.open_read_bytes` завершается `OSError: open_read: specified file not found in archive`.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить открытие, сканирование и редактирование с повторным открытием, относительные и абсолютные targets.
- [x] Проверить независимую ZIP/XML-сверку связей, SheetId и контроль на другом листе по [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md).

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Из ревью [56](56-shared-formula-relative-references.md) на `0505895`. В конец workbook.xml внутри workbook с листом Report добавить `<extLst><ext uri="{12345678-ABCD-EF01-2345-6789ABCD1234}" xmlns:other="urn:other"><other:sheet name="C1" r:id="rId1"/></ext></extLst>`. Оба reader принимают посторонний элемент за настоящий лист. `worksheet("C1")` возвращает дубль Report. В shared A1:A2 оба reader раскрывают `=SUM(C1:Report!D7)` в `=SUM(C1:Report!D8)` вместо `=SUM(C2:Report!D8)`. Для определения SheetId использовать только `workbook/sheets/sheet`. Проверить обычное чтение, scan и сохранение, не допуская ложного разрешения имён через чужие расширения.

## Answer

На `723c4ed` абсолютный Target приводил к поиску `xl/xl/worksheets/sheet1.xml`.
Ложный лист C1 попадал в оба reader и менял смысл shared Formula.
Теперь чтение, scan и patch разрешают только `workbook/sheets/sheet` через
namespace атрибута связи и URI от корня пакета либо каталога исходного part.
Для несовместимых с calamine путей, префиксов или посторонних sheet адаптер
передаёт ему временные имена в памяти, копируя сжатые записи ZIP без распаковки.
Патчер сохраняет исходные URI и ID. Два листа с одним URI и ссылка на styles.xml
вместо Worksheet отклоняются.

Проверены шесть видов пути, выбор второго листа Sales через sheet1.xml,
сохранность Link и контрольной ячейки соседнего листа, связи Table у листа
в корне пакета, альтернативные префиксы и ложные sheet. После изменения A1
выражение A2 в XML и после открытия равно `=SUM(C2:Report!D8)`.
Сравнение ZIP/XML проверяет список записей, значения, sheetId, r:id и Target.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'worksheet_relationship_targets or worksheet_relationship_rejects_wrong_part or worksheet_identity_uses_workbook_namespaces or root_worksheet_resolves_table_relationships or hyperlink or table_relationships or renamed_worksheet_part or shared_formula or shared_anchor or package_relationships or consistent_relationships or date_1904 or prefixed or pivot'` — 81 passed после пересборки `bash target/ruxcel-rebuild.sh`.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline --lib -- edits_relationship_attributes_and_parts patches_opened_workbook_without_python writes_new_domain_workbook_without_python` — 3 passed.
- `cargo fmt --manifest-path src/adapters/Cargo.toml -- --check` прошёл.
  При прямом запуске mypy для workbook.py остаются 10 исходных ошибок.
  Отдельный clippy адаптера с `-D warnings` сообщает о шести прежних
  замечаниях type_complexity и useless_conversion вне изменений.

### По ревью e247f31

На `832c983` воспроизведены и исправлены пять расхождений.

- При XML-сущностях в имени part или ID и посторонних Relationship
  calamine получает проверенную карту Worksheet. Для обычных связей
  используется исходный буфер. Запись Sales меняет 24 на 48, Other остаётся 91.
- Чтение и scan отклоняют повторные имена, sheetId и Relationship Id,
  неподходящий Type и Target с завершающим слешем. Пробелы вокруг sheetId
  допускаются, значения `1` и ` 01 ` считаются одним числовым ID.
- Система дат учитывает namespace настоящего workbookPr. После замены
  префиксов и редактирования сохраняются 2 и 3 января 1904 года.
- Оба reader отклоняют пустой part и корень Worksheet с чужим namespace.
- При открытии глубина XML проверяется до calamine и для Worksheet с
  расширениями `.XML` и `.dat`. Лимиты streaming и типы BatchCell не менялись.

`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=line -k 'worksheet_relationship or worksheet_identity or worksheet_depth_limit or worksheet_readers or load_limit or root_worksheet or hyperlink or table_relationships or renamed_worksheet_part or shared_formula or shared_anchor or package_relationships or consistent_relationships or date_1904 or prefixed or pivot or scan_batches'` — 116 passed.
Три Rust-теста и проверка форматирования выше прошли повторно.
В mypy и отдельном clippy адаптера остаются те же 10 и 6 замечаний.

### По ревью 2a878d2

На `c3be9a7` значения date1904 `" 1 "` и `" true "` сдвигали дату
1904-01-02 на 1900-01-01. После удаления пробелов при чтении обычный
reader и scan возвращают 1904-01-02, при записи 1904-01-03 сериализуется
как 2. Исходный атрибут сохраняется.

Для Worksheet отклоняются пустые сегменты Target и переходы выше корня
пакета до нормализации пути. Воспроизведены и проверены шесть случаев
для относительных и абсолютных путей. Общий нормализатор не менялся.

После пересборки предыдущая выборка pytest дала 124 passed.
Прошли три Rust-теста, cargo fmt и ruff-check. Прямой mypy для workbook.py
показывает те же 10 ошибок, что на `c3be9a7`.
