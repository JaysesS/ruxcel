# 61. Сохранять не редактируемые через Style атрибуты исходного xf

Type: task
Status: resolved
Blocked by: 40

## What to build

Сохранять не редактируемые через публичный API поля исходного стиля при изменении других полей согласно [контракту Style](../../excel-engine/spec.md#implementation-decisions). Не расширять Style и не добавлять публичные настройки protection.

## Проблема и воспроизведение

На `ef255c0` через установленный Python API. Создать A1 с числом и `Style(number_format='0.00')`. В `xl/styles.xml` исходной книги добавить `quotePrefix="1" pivotButton="1"` к `cellXfs/xf` по индексу `s` этой ячейки. Открыть через `open_edit_bytes`. Без правок оба атрибута остаются. После `cell('A1').patch_style(Style(font=Font(italic=True)))` у нового xf этих атрибутов больше нет. Воспроизведено в ревью [40](40-full-style-serialization.md) и независимо подтверждено повторной проверкой XML.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить `quotePrefix` и `pivotButton` на изменённой и соседней ячейках в XML до и после двух сохранений и повторного открытия. Не изменять исходный xf и его ID у соседней ячейки.
- [x] Проверить изменение через Cell и Range, повторный patch и замену значения без явного Style. Не переносить чужие атрибуты при совпадении видимых частей Style, при очистке или переносе публичного Style на другую ячейку.
- [x] Проверить сохранность неизменённого цвета theme/indexed с tint при patch и материализацию RGB при явной замене через `set_style(cell.style)`.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При проверке [40](40-full-style-serialization.md) на `6cb74cc` выявлено, что для xl/styles.xml, переписанного через `ElementTree.tostring(ElementTree.fromstring(xml),encoding='unicode')`, reader пропускает именованные через префикс исходные `cellXfs/xf`. В A1 с `Style(number_format='0.00',font=Font(italic=True))` видны General и italic=False. Для сохранения атрибутов исходных xf проверять чтение Style также при префиксе SpreadsheetML. Использовать пространство имён, включая разбор полей цветов и их запись при patch. Корректная запись новых numFmt и xf в namespace листа стилей проверяется в 40.

## Answer

На установленном wheel воспроизведены потеря флагов при patch, чтение
`General` вместо `0.00` с префиксом SpreadsheetML и смещение индексов из-за
комментариев с `xf` и `font`. При смене шрифта в ячейке с формулой
`xfId="1"` становился `0`, исчезали `applyProtection` и
`protection locked="0" hidden="1"`. Смена префикса DrawingML в теме также
приводила к потере цвета.

Reader разбирает записи и цвета по пространствам имён. Workbook IR хранит
ссылку на исходный стиль, признаки изменения его частей и цвет без XML.
Исходные атрибуты остаются в адаптере. Патчер различает новые
`xf` по полному содержимому, сохраняя исходные записи и их индексы. Проверены
чтение, Cell и Range, повторный patch, запись значения, commit, повторное
сохранение и открытие, очистка и перенос публичного Style. Цвет сверяется
по фактическим ссылкам на шрифт, заливку и границу до и после замены на RGB.
Публичный API не менялся.

После ревью `5632740` воспроизведено изменение флагов `apply*`, потеря
`readingOrder` и второго цвета заливки `darkGrid` при изменении одного
шрифта. Патчер повторно использует исходные ссылки на нетронутые части
стиля и меняет только заданные группы. Проверены пустые вложенные patch,
изменение отступа и явный сброс выравнивания. Для `xfId` reader сверяет
ссылку с фактическим числом записей в `cellStyleXfs`. При одной записи
и `xfId="12"` оба режима открытия возвращают `OSError` даже при
`count="13"`. Поддержаны файлы без ссылки или без секции базовых стилей.

Восстановлено чтение цветов по индексам 0–7, с учётом собственной палитры
книги и независимым разрешением каждой роли темы. При `tint="-0.5"` проверены
индекс 2 (`#800000`), переопределённый индекс 10 (`#008000`) и accent1
(`#254061`) в присутствии `sysClr` без `lastClr` или `prstClr` в другой роли.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли 133 проверки
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'style or direct_alignment_rotation or patches_nested_font or source_xf or keeps_protection or theme or color'`.
Прошли Rust-тесты корня (6), domain (27), application (2), adapters (20),
`cargo fmt`, `cargo check`, штатный Clippy, Ruff и `mypy scripts/*.py`.
Дополнительный Clippy для adapters с `-D warnings` сообщает о четырёх
существовавших на `28672dd` предупреждениях в `ooxml.rs` вне правок задачи
(`type_complexity` и три `useless_conversion`). В desktop Excel не проверялось.
