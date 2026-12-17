# 40. Сохранить полный прямой Style и оформление пустых ячеек

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Сохранить прямой Style всех поддерживаемых частей, включая ячейки без значения, при создании и редактировании.

## Проблема и воспроизведение

На `9195508` через установленный Python API. `test_worksheet_round_trips_full_direct_style_and_formula_cache` получает Calibri вместо Arial после создания и редактирования. Один `set_style` с форматом `0.00` на незаполненной A1:A1 даёт `<sheetData/>` и `General` после чтения.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить font, fill, border, alignment и number format в XML и при повторном открытии.
- [ ] Проверить стилизованный Blank и сохранение Style при замене значения, включая semantic format. Проверка cache выделена в 41.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
