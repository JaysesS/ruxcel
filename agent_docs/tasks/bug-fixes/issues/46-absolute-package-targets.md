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
