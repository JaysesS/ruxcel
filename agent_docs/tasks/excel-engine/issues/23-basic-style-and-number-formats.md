# 23: Базовый Style и number formats

Type: task
Status: resolved
Blocked by: 18, 21, bug-fixes/01, 47

## What to build

Пользователь может получить и полностью заменить direct Style ячейки, включая корректный приоритет number format при записи semantic values.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), разделы Style и приоритета number format, а также [глоссарий Ruxcel](../../../CONTEXT.md). `cell.style` — полный отсоединённый Style без внутренних StyleId; protection не входит в v1.

## Acceptance criteria

- [x] `cell.style` возвращает полный direct Style, а `write(..., style=...)` заменяет его.
- [x] Приоритет style format, semantic format и существующего format соответствует спецификации.

## Предыдущая реализация

Добавлен неизменяемый `Style(number_format=...)`, direct style ячейки и
семантические `money`/`percent` formats с корректным приоритетом записи.

## Аудит 2026-09-11

StyleData содержит только number_format и Font(bold,color) (src/lib.rs:194); отсутствуют Fill/Border/Alignment, остальные Font-поля и Style.default. from_xlsx создаёт пустую styles map (:2153), поэтому полный direct Style не читается.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

Реализованы immutable `Style`, `Font`, `Fill`, `Border`, `BorderSide`,
`Alignment` и `Color`, чтение и запись полного direct style и priority number
format. При открытии XLSX theme/indexed/tint colors нормализуются в публичный
RGB, а их исходная OOXML-форма сохраняется при patch без смены color.
