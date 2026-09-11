# 21: Минимальное редактирование открытого XLSX

Type: task
Status: resolved
Blocked by: 14

## What to build

Пользователь может открыть существующий XLSX для редактирования, изменить text или number и сохранить результат без потери поддерживаемой базовой модели.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md) и [глоссарий Ruxcel](../../../CONTEXT.md). Открытый Workbook сохраняется OOXML Patcher-ом, а не writer-ом нового Workbook.

## Acceptance criteria

- [x] `open_edit` и `open_edit_bytes` возвращают редактируемый Workbook.
- [x] Изменение text/number в открытом XLSX сохраняется и доступно после повторного открытия.

## Answer

Добавлены `Workbook.open_edit` и `Workbook.open_edit_bytes`. Их сохранение
патчит исходный XLSX-пакет и заменяет только изменённые text/number ячейки.
