# 44. Записать данные в пустой лист открытой Workbook

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Редактирование корректного пустого Worksheet поддерживает те же записи, что и лист с развёрнутым XML.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Создать Workbook с пустым листом, открыть через `open_edit_bytes`, записать число в A1 и вызвать `to_bytes`. Для `<sheetData/>` возникает `RuntimeError: missing sheet data`.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить `<sheetData/>` и `<sheetData></sheetData>`, первую запись, повторные сохранения и повторное открытие.
- [ ] Проверить сохранность layout, Style, связей и данных другого листа. Контроль без изменений не должен терять исходные объекты.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
