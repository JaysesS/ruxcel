# 61. Сохранять не редактируемые через Style атрибуты исходного xf

Type: task
Status: ready-for-agent
Blocked by: 40

## What to build

Сохранять не редактируемые через публичный API поля исходного стиля при изменении других полей согласно [контракту Style](../../excel-engine/spec.md#implementation-decisions). Не расширять Style и не добавлять публичные настройки protection.

## Проблема и воспроизведение

На `ef255c0` через установленный Python API. Создать A1 с числом и `Style(number_format='0.00')`. В `xl/styles.xml` исходной книги добавить `quotePrefix="1" pivotButton="1"` к `cellXfs/xf` по индексу `s` этой ячейки. Открыть через `open_edit_bytes`. Без правок оба атрибута остаются. После `cell('A1').patch_style(Style(font=Font(italic=True)))` у нового xf этих атрибутов больше нет. Воспроизведено в ревью [40](40-full-style-serialization.md) и независимо подтверждено повторной проверкой XML.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить `quotePrefix` и `pivotButton` на изменённой и соседней ячейках в XML до и после двух сохранений и повторного открытия. Не изменять исходный xf и его ID у соседней ячейки.
- [ ] Проверить изменение через Cell и Range, повторный patch и замену значения без явного Style. Не переносить чужие атрибуты при совпадении видимых частей Style, при очистке или переносе публичного Style на другую ячейку.
- [ ] Проверить сохранность неизменённого цвета theme/indexed с tint при patch и материализацию RGB при явной замене через `set_style(cell.style)`.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При проверке [40](40-full-style-serialization.md) на `6cb74cc` выявлено, что для xl/styles.xml, переписанного через `ElementTree.tostring(ElementTree.fromstring(xml),encoding='unicode')`, reader пропускает именованные через префикс исходные `cellXfs/xf`. В A1 с `Style(number_format='0.00',font=Font(italic=True))` видны General и italic=False. Для сохранения атрибутов исходных xf проверять чтение Style также при префиксе SpreadsheetML. Использовать пространство имён, включая разбор полей цветов и их запись при patch. Корректная запись новых numFmt и xf в namespace листа стилей проверяется в 40.
