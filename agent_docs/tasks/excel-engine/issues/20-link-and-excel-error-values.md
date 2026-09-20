# 20: Link и ExcelError values

Type: task
Status: resolved
Blocked by: 15

## What to build

Пользователь может записывать и читать нативные Excel Link и ExcelError через типизированный Cell API.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила Link и Excel errors, и [глоссарий Ruxcel](../../../CONTEXT.md). Для Link raw `cell.value` — URL назначения; display text не обязателен.

## Acceptance criteria

- [ ] Link и ExcelError переживают XLSX round-trip с верным CellType и typed accessor.
- [ ] URL без display text отображается как URL.

## Предыдущая реализация

Добавлены `link` и `error` aliases, `CellType.LINK`/`CellType.ERROR`,
типизированные accessors и `ExcelError`. Ссылки и нативные Excel error cells
сохраняются и читаются после XLSX round-trip.

## Аудит 2026-09-11

Link хранится как URL String (src/lib.rs:244, :6007); нет display text и публичного Link value object. Простой URL и ExcelError реализованы.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Принятый API

[47 Q2](47-public-api-decisions.md#q2--formula-link-и-template-options)
определяет `Link(url, display_text=None)`; остаётся только техническая
зависимость 15.

## Answer

Добавлен immutable `Link(url, display_text=None)`. Строковый shorthand сохранён;
Link и ExcelError проходят XLSX round-trip через typed accessors.
