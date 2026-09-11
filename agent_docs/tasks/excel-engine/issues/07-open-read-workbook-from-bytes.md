# 07: Открытие Workbook из bytes в read-only режиме

Type: task
Status: ready-for-agent
Blocked by: 05, bug-fixes/10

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

Bytes-open реализован, но Worksheet из ReadWorkbook изменяем (src/lib.rs:3141).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.
