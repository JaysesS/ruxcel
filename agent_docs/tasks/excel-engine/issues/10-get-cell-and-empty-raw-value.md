# 10: Получение Cell и пустого raw value

Type: task
Status: resolved
Blocked by: 09

## What to build

Пользователь может получить `worksheet.cell(address)` и видит `""` как raw value отсутствующей ячейки.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Workbook и ячейки», и [глоссарий Ruxcel](../../../CONTEXT.md). `Cell read view` ленив; `cell.value` всегда строковый, а blank возвращает пустую строку.

## Acceptance criteria

- [ ] Корректный A1-адрес возвращает Cell read view.
- [ ] У пустой ячейки `cell.value == ""`.

## Answer

`Worksheet.cell(address)` возвращает ленивый `Cell`; у пустой ячейки
`Cell.value` возвращает пустую строку.
