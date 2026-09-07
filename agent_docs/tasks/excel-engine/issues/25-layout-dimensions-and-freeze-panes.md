# 25: Размеры строк/колонок и freeze panes

Type: task
Status: resolved
Blocked by: 21

## What to build

Пользователь может настроить размеры строк и колонок, а также freeze panes в новом или открытом Workbook.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), matrix scope и [глоссарий Ruxcel](../../../CONTEXT.md). Layout — часть поддерживаемой Workbook IR и обязан сохраняться при round-trip.

## Acceptance criteria

- [ ] Размеры строк и колонок сохраняются в XLSX и читаются после round-trip.
- [ ] Freeze panes сохраняются для нового и открытого Workbook.

## Answer

Worksheet хранит ширины колонок, высоты строк и freeze panes в Workbook IR, читает их из XLSX и сохраняет при создании или patch-save открытой книги.
