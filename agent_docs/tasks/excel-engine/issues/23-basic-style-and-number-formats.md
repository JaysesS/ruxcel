# 23: Базовый Style и number formats

Type: task
Status: resolved
Blocked by: 18, 21

## What to build

Пользователь может получить и полностью заменить direct Style ячейки, включая корректный приоритет number format при записи semantic values.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), разделы Style и приоритета number format, а также [глоссарий Ruxcel](../../../CONTEXT.md). `cell.style` — полный отсоединённый Style без внутренних StyleId; protection не входит в v1.

## Acceptance criteria

- [x] `cell.style` возвращает полный direct Style, а `write(..., style=...)` заменяет его.
- [x] Приоритет style format, semantic format и существующего format соответствует спецификации.

## Answer

Добавлен неизменяемый `Style(number_format=...)`, direct style ячейки и
семантические `money`/`percent` formats с корректным приоритетом записи.
