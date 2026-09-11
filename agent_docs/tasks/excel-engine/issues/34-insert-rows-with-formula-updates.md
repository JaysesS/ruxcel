# 34: Вставка строк с обновлением formulas

Type: task
Status: resolved
Blocked by: 25, 33

## What to build

Пользователь может вставить целые строки и получить корректно обновлённые поддерживаемые A1-ссылки в formulas.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0004](../../../adr/0004-formula-aware-row-insertion.md) и [глоссарий Ruxcel](../../../CONTEXT.md). `insert_rows` требует `commit()`; внешние workbook-ссылки, 3D и нераспознанные formula-конструкции должны отказать до изменения.

## Acceptance criteria

- [ ] Вставка обновляет A1 ranges и absolute/mixed ссылки по контракту.
- [ ] Неподдерживаемая формула или пересечение Table/Pivot output оставляет Workbook неизменным.

## Answer

`Worksheet.insert_rows(row, count=1, format_from="above")` сдвигает строки,
direct styles, row heights, freeze panes, merges и поддерживаемые A1 formulas.
Перед structural edit нужен `Workbook.commit()`; внешние, 3D и
нераспознанные formula-конструкции отклоняются до изменения. Отдельно
зафиксирована проблема сохранения structural edit в `open_edit` —
`bug-fixes/13`.
