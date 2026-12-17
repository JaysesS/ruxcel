# 72. Удалять связи Table независимо от записи XML-атрибутов

Type: task
Status: resolved
Blocked by: 71

## What to build

Согласовать удаление Table в открытой книге с чтением её relationship. Определять связи по XML и фактической цели. Сохранять соседние объекты и согласованный XLSX.

## Проблема и воспроизведение

На `d432e78` через установленный Python API. Создать на Report две Table с именами Orders и Units в G1:G2 и I1:I2. В `xl/worksheets/_rels/sheet1.xml.rels` заменить `Id="rId1"` на `Id='rId1'`. После `open_edit_bytes`, `worksheet('Report').table('Orders').delete()` и `to_bytes()` в ZIP нет `xl/tables/table1.xml`, но на него по-прежнему указывает связь и остался `tablePart`. `open_read_bytes` завершается `OSError`. Отдельно подтверждено без CDATA при ревью [71](71-worksheet-cdata-values.md).

## Ожидаемое поведение и Acceptance criteria

- [x] Воспроизвести на обычной книге с двумя таблицами. Проверить одинарные кавычки, изменение порядка атрибутов, XML-префикс и перевод строки. Сохранить удаление последней таблицы.
- [x] Проверить `tableParts`, число элементов, `.rels`, content types, наличие частей и данные соседней таблицы. Проверить повторное сохранение и открытие, в том числе при XML-подобном тексте в ячейке. Не удалять несвязанные targets.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При проверке до исправления на `c403b58` удаление второй Table также
оставляло лишнюю связь при префиксе и переносе строки. Изменение одного
лишь порядка атрибутов прошло. При совпадении Target с внешним отношением
удалялась и внешняя связь. Одинарные кавычки в Override оставляли запись
об удалённой части в `[Content_Types].xml`. Проверить эти случаи отдельно.

## Answer

На `5ee64ab` в установленном пакете 4 варианта записи relationship дали
`OSError` при повторном открытии, перестановка атрибутов прошла. Ещё один
тест подтвердил потерю внешней ссылки с тем же Target. Патчер разбивал
XML по строке `<Relationship ` и искал атрибуты в двойных кавычках.
Теперь он читает внутренние связи через `next_internal_relationship` и
сопоставляет путь относительно листа с частью удалённой Table.

После исправления связей прошли 6 тестов. Два дополнительных теста выявили
лишний Override при одинарных кавычках и потерю Override соседней Table
при явном `</Override>`. Патчер теперь удаляет в content types только XML-элемент
с соответствующим PartName, учитывая обе формы закрытия тега.

После пересборки wheel на CPython 3.14 прошли все 8 новых E2E и 65 смежных.
Проверены ZIP/XML, данные соседней Table, удаление последней Table, CDATA,
внешний Link и повторное сохранение. Отдельная проверка в памяти с удалением
обеих Table и добавлением новой сохранила `table3.xml` и `rId3` при повторных
сохранениях. Прошли Ruff, `cargo fmt -- --check`, `cargo check --locked --offline --lib`,
`cargo clippy --locked --offline -p ruxcel-adapters --all-targets -- -D warnings`
и `mypy scripts/*.py`.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'excel_table_delete or worksheet_cdata or root_worksheet_resolves_table_relationships or open_edit_add_worksheet or open_edit_adds_excel_table or excel_table_name_reuse or worksheet_clear or clear_worksheet or open_edit_clear'
```

### Доработка после ревью `d1daccd`

При `TargetMode="External"` у самой связи Table чтение принимало таблицу,
а удаление оставляло ссылку на отсутствующую часть. Отсутствие связи
с указанным Id или атрибута Target скрывало таблицу. При неверном или
отсутствующем Type чтение принимало чужую связь за Table. Теперь
`open_read_bytes` и `open_edit_bytes` во всех пяти случаях возвращают
`OSError` с путём листа и Id. Проверка касается связей, на которые указывают
`tablePart`. Внешний Link с тем же Target сохраняется.

При `PartName="/xl/tables/TABLE1.xml"` оставался Override, из-за которого
добавление новой Table после повторного открытия приводило к `OSError`
в `to_bytes()`. Патчер сравнивает имена удалённых частей без учёта
ASCII-регистра. Проверены сохранение новой Table в K1 и повторная запись
с сохранением данных соседней Table.

После пересборки поверх `e815a2c` прошли 124 E2E, включая Pivot, Strict и
Link, и Rust-тест `edits_relationship_attributes_and_parts`. Отдельно
проверены связи с XML-префиксом и явным `TargetMode='Internal'` для обоих
URI Table. Прошли Ruff, rustfmt, cargo check, Clippy и mypy для скриптов.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'excel_table_rejects_invalid_relationship or excel_table_delete or worksheet_cdata or root_worksheet_resolves_table_relationships or open_edit_add_worksheet or open_edit_adds_excel_table or excel_table_name_reuse or worksheet_clear or clear_worksheet or open_edit_clear or pivot or hyperlink'
```
