# 20: Link и ExcelError values

Type: task
Status: resolved
Blocked by: 15

## What to build

Пользователь может записывать и читать нативные Excel Link и ExcelError через типизированный Cell API.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила Link и Excel errors, и [глоссарий Ruxcel](../../../CONTEXT.md). Для Link raw `cell.value` — URL назначения; display text не обязателен.

## Acceptance criteria

- [x] Link и ExcelError переживают XLSX round-trip с верным CellType и typed accessor.
- [x] URL без display text отображается как URL.

## Answer

Добавлены `link` и `error` aliases, `CellType.LINK`/`CellType.ERROR`,
типизированные accessors и `ExcelError`. Ссылки и нативные Excel error cells
сохраняются и читаются после XLSX round-trip.
