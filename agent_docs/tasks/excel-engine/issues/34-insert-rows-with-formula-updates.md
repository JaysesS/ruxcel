# 34: Вставка строк с обновлением formulas

Type: task
Status: ready-for-agent
Blocked by: 33, bug-fixes/13, bug-fixes/30, bug-fixes/31, 46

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

## Остаток на 2026-12-17

[13](../../bug-fixes/issues/13-open-edit-insert-rows.md) и выбор среды
[45](45-release-support-matrix.md#comments) завершены. Отдельно проверить
[синтаксис ссылок](../../bug-fixes/issues/30-insert-row-reference-tokens.md),
[межлистовые ссылки](../../bug-fixes/issues/31-open-edit-insert-dependent-sheets.md)
и [наследование Style](../../bug-fixes/issues/38-insert-source-style.md)
до замеров. Финальный результат сверить с [46](46-desktop-excel-acceptance.md)
для вставки перед, внутри и после merge, hyperlink и freeze panes.
При расхождении исправить код и повторить приёмку до baseline.
