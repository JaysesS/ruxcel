# 34: Вставка строк с обновлением formulas

Type: task
Status: needs-info
Blocked by: 25, 33, bug-fixes/13, bug-fixes/15, 46

## What to build

Пользователь может вставить целые строки и получить корректно обновлённые поддерживаемые A1-ссылки в formulas.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0004](../../../adr/0004-formula-aware-row-insertion.md) и [глоссарий Ruxcel](../../../CONTEXT.md). `insert_rows` требует `commit()`; внешние workbook-ссылки, 3D и нераспознанные formula-конструкции должны отказать до изменения.

## Acceptance criteria

- [ ] Вставка обновляет A1 ranges и absolute/mixed ссылки по контракту.
- [ ] Неподдерживаемая формула или пересечение Table/Pivot output оставляет Workbook неизменным.

## Предыдущая реализация

`Worksheet.insert_rows(row, count=1, format_from="above")` сдвигает строки,
direct styles, row heights, freeze panes, merges и поддерживаемые A1 formulas.
Перед structural edit нужен `Workbook.commit()`; внешние, 3D и
нераспознанные formula-конструкции отклоняются до изменения. Отдельно
зафиксирована проблема сохранения structural edit в `open_edit` —
`bug-fixes/13`.

## Аудит 2026-09-11

Сдвиг IR не переносится patcher-ом в open_edit; отсутствует нормативный desktop fixture для merge/hyperlink/freeze insertion.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Ответы, необходимые для закрытия задачи

- [45 Q2 — desktop Excel](45-release-support-matrix.md#q2--desktop-excel).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
