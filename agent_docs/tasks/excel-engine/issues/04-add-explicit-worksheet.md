# 04: Добавление явного Worksheet

Type: task
Status: resolved
Blocked by: 03

## What to build

Пользователь может добавить в Workbook явно названный `Worksheet`, не полагаясь на active sheet.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), разделы «Workbook и ячейки» и Implementation Decisions, а также [глоссарий Ruxcel](../../../CONTEXT.md). Использовать согласованный термин `Worksheet`.

## Acceptance criteria

- [x] `Workbook.add_worksheet(name)` создаёт явно именованный Worksheet.
- [x] Созданный Worksheet принадлежит Workbook и доступен для дальнейших операций.

## Answer

`Workbook.add_worksheet(name)` создаёт связанный с Workbook `Worksheet` и
проверяет имя до изменения состояния.
