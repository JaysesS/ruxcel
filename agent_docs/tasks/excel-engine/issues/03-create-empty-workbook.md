# 03: Создание пустого Workbook

Type: task
Status: resolved
Blocked by: 01

## What to build

Пользователь может создать в памяти новый `Workbook` через `Workbook.new()`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Модель состояний Workbook», и [глоссарий Ruxcel](../../../CONTEXT.md). `Workbook` — Excel-книга, а не файл; у него не должно быть неявного active sheet.

## Acceptance criteria

- [x] `Workbook.new()` возвращает редактируемый Workbook.
- [x] Новый Workbook не создаёт неявный Worksheet.

## Answer

`Workbook.new()` создаёт пустой редактируемый Workbook без неявного Worksheet.
