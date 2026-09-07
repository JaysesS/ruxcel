# 07: Открытие Workbook из bytes в read-only режиме

Type: task
Status: resolved
Blocked by: 05

## What to build

Пользователь может открыть XLSX bytes через `Workbook.open_read_bytes()` и получить неизменяемый `ReadWorkbook`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Модель состояний Workbook», и [глоссарий Ruxcel](../../../CONTEXT.md). `ReadWorkbook` предназначен только для чтения: mutation и save в нём недоступны.

## Acceptance criteria

- [x] `open_read_bytes()` открывает валидный XLSX и возвращает ReadWorkbook.
- [x] ReadWorkbook не предоставляет mutation и save.

## Answer

`Workbook.open_read_bytes()` валидирует XLSX через calamine и возвращает
отдельный неизменяемый `ReadWorkbook` без методов изменения или сохранения.
