# 11: Чтение text raw value из XLSX

Type: task
Status: resolved
Blocked by: 10

## What to build

Пользователь после открытия XLSX может прочитать текстовое содержимое существующей ячейки через `cell.value`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), контракт `cell.value`, и [глоссарий Ruxcel](../../../CONTEXT.md). Raw value не должен требовать загрузки метаданных ячейки.

## Acceptance criteria

- [x] Текстовая ячейка из XLSX возвращает исходный текст через `cell.value`.
- [x] Чтение value не требует обращения к type-specific metadata.

## Answer

`ReadWorkbook` загружает текстовые значения по координатам, а `cell.value` возвращает сохранённый raw text без type-specific metadata.
