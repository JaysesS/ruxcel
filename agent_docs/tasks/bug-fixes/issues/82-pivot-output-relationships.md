# 82. Разрешать выходной лист Pivot по фактической связи

Type: task
Status: ready-for-agent
Blocked by: 15, 45, 72

## What to build

Разрешать Pivot по отношениям выходного Worksheet с определением Pivot и проверенному cache. Учитывать внутреннюю связь с типом pivotTable, включая книги без дополнительной разметки листа. Если `pivotTableParts` явно присутствует, сохранить проверку указанных идентификаторов. Согласовать чтение и удаление. См. [B15](15-pivot-range-source-and-package-validation.md) и [подготовку E46](../../excel-engine/issues/46-desktop-excel-acceptance.md).

## Проблема и воспроизведение

На `39f0868` через установленный Python API. В `_sales_pivot_package()` изменить `Id="rId1"` на `Id='rId1'` в `xl/worksheets/_rels/sheet2.xml.rels` без изменения значения. Проверка связей проходит, но `open_edit_bytes` выдаёт `invalid Pivot package: output relationship`. При наличии корректной связи с `pivotTableDefinition`, её cache и content types, но без дополнительного `pivotTableParts` в XML листа, получаем `missing output`. Контрольный исходник открывается, защищает источник и очищает лист Pivot.

## Ожидаемое поведение и Acceptance criteria

- [ ] Сверить равнозначные формы XML, связь без дополнительного элемента на листе и уже поддержанные пакеты. Не принимать внешнюю связь, отсутствующий target, неверный тип содержимого или оборванное объявление за нужный Pivot.
- [ ] Проверить защиту источника и выходной области, сохранение исходной привязки и refresh, разрешённую очистку выходного листа, повторное открытие и отсутствие висячих связей. Общий cache сохранять при наличии второго потребителя. Не добавлять API создания Pivot.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
