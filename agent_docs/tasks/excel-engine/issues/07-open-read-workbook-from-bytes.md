# 07: Открытие Workbook из bytes в read-only режиме

Type: task
Status: resolved

## What to build

Пользователь может открыть XLSX bytes через `Workbook.open_read_bytes()` и получить неизменяемый `ReadWorkbook`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Модель состояний Workbook», и [глоссарий Ruxcel](../../../CONTEXT.md). `ReadWorkbook` предназначен только для чтения: mutation и save в нём недоступны.

## Acceptance criteria

- [ ] `open_read_bytes()` открывает валидный XLSX и возвращает ReadWorkbook.
- [ ] ReadWorkbook не предоставляет mutation и save.

## Предыдущая реализация

`Workbook.open_read_bytes()` валидирует XLSX через calamine и возвращает
отдельный неизменяемый `ReadWorkbook` без методов изменения или сохранения.

## Аудит 2026-09-11

Bytes-open возвращает read-only состояние; mutation через Worksheet, Range,
Cell и ExcelTable отклоняется до изменения состояния.

## Answer

`open_read_bytes()` возвращает `ReadWorkbook` без save и mutation; детали
защиты read-only состояния исправлены в
[bug-fixes/10](../../bug-fixes/issues/10-read-workbook-allows-mutation.md).
