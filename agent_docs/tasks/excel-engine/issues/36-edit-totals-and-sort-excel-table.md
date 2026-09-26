# 36: Изменение, totals и сортировка Excel Table

Type: task
Status: resolved
Blocked by: none

## What to build

Пользователь может атомарно применить обновлённый TableSpec, настроить totals и стабильно отсортировать body Table.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Excel Table и Range.clear, а также [глоссарий Ruxcel](../../../CONTEXT.md). `apply_spec` — единственный путь изменения; blank сортируется последним, а Formula/Error/Link и смешанные ключи дают ValueError.

## Acceptance criteria

- [ ] `apply_spec` применяет допустимые totals/style/range изменения атомарно.
- [ ] Сортировка сохраняет стабильный порядок и переносит вместе с ячейкой style, Formula и Link relationship.

## Предыдущая реализация

`ExcelTable.apply_spec()` валидирует новый range, headers, имя, totals и sort
keys до изменения Workbook. `SortKey` стабильно сортирует body Table; blank
всегда остаётся последним, а Formula, Error, Link и смешанные типы sort key
отклоняются. При перемещении строки сохраняются её values, styles, formulas,
links и pending patches; totals сериализуется в native Table metadata.

## Аудит 2026-09-11

ExcelTable.delete отсутствует (src/lib.rs:898); writer игнорирует TableData.style и поддерживает лишь sum totals (:1971). apply_spec меняет headers metadata без обновления header cells (:928); обычные изменения существующей Table не попадают в patcher (:2619).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q3 — TableSpec](47-public-api-decisions.md#q3--tablespec).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

`apply_spec` creates/removes a physical totals row, sorts only body rows, and all supported totals functions round-trip. `ExcelTable.delete()` removes the Table, its data/styles and opened-package OOXML parts.
