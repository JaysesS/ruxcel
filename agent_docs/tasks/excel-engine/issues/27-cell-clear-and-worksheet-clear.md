# 27: Cell clear и Worksheet clear

Type: task
Status: resolved
Blocked by: 24, 26

## What to build

Пользователь может полностью очистить одну Cell или целый Worksheet согласно различию между Clear и Blank.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), разделы Clear и merge, и [глоссарий Ruxcel](../../../CONTEXT.md). `cell.clear()` удаляет value, style и пересекающийся merge; `worksheet.clear()` также удаляет layout, Tables и freeze panes, сохраняя имя листа.

## Acceptance criteria

- [x] Очистка Cell удаляет её value/style и снимает пересекающийся merge.
- [x] Очистка Worksheet удаляет его содержимое и layout, но сохраняет имя.

## Answer

`Cell.clear()` удаляет value и direct style, отменяя пересекающийся merge; `Worksheet.clear()` очищает содержимое, размеры и freeze panes, сохраняя имя листа.
