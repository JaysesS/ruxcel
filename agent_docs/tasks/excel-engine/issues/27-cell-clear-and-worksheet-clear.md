# 27: Cell clear и Worksheet clear

Type: task
Status: needs-info
Blocked by: 24, 26, bug-fixes/15

## What to build

Пользователь может полностью очистить одну Cell или целый Worksheet согласно различию между Clear и Blank.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), разделы Clear и merge, и [глоссарий Ruxcel](../../../CONTEXT.md). `cell.clear()` удаляет value, style и пересекающийся merge; `worksheet.clear()` также удаляет layout, Tables и freeze panes, сохраняя имя листа.

## Acceptance criteria

- [ ] Очистка Cell удаляет её value/style и снимает пересекающийся merge.
- [ ] Очистка Worksheet удаляет его содержимое и layout, но сохраняет имя.

## Предыдущая реализация

`Cell.clear()` удаляет value и direct style, отменяя пересекающийся merge; `Worksheet.clear()` очищает содержимое, размеры и freeze panes, сохраняя имя листа.

## Аудит 2026-09-11

bug-fixes/03 устранила подавление последующих patches и очистила OOXML data,
layout и Table parts; остаётся проверка межлистовых Pivot dependencies.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Ответы, необходимые для закрытия задачи

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
