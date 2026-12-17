# 46. Разрешать абсолютные пути Worksheet в relationships

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Разрешать абсолютный URI от корня пакета, относительный от каталога исходного part. Сохранение должно менять нужный лист без дублирования путей и потери объектов.

## Проблема и воспроизведение

На `500ba41` через установленный Python API. В книге Sales c числом 24 в B2 заменить значение `Target="worksheets/sheet1.xml"` в `xl/_rels/workbook.xml.rels` на `Target="/xl/worksheets/sheet1.xml"`. `Workbook.open_read_bytes` завершается `OSError: open_read: specified file not found in archive`.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить открытие, сканирование и редактирование с повторным открытием, относительные и абсолютные targets.
- [ ] Проверить независимую ZIP/XML-сверку связей, SheetId и контроль на другом листе по [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md).

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Из ревью [56](56-shared-formula-relative-references.md) на `0505895`. В конец workbook.xml внутри workbook с листом Report добавить `<extLst><ext uri="{12345678-ABCD-EF01-2345-6789ABCD1234}" xmlns:other="urn:other"><other:sheet name="C1" r:id="rId1"/></ext></extLst>`. Оба reader принимают посторонний элемент за настоящий лист. `worksheet("C1")` возвращает дубль Report. В shared A1:A2 оба reader раскрывают `=SUM(C1:Report!D7)` в `=SUM(C1:Report!D8)` вместо `=SUM(C2:Report!D8)`. Для определения SheetId использовать только `workbook/sheets/sheet`. Проверить обычное чтение, scan и сохранение, не допуская ложного разрешения имён через чужие расширения.
