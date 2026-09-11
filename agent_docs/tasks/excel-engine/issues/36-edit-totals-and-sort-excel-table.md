# 36: Изменение, totals и сортировка Excel Table

Type: task
Status: resolved
Blocked by: 35

## What to build

Пользователь может атомарно применить обновлённый TableSpec, настроить totals и стабильно отсортировать body Table.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Excel Table и Range.clear, а также [глоссарий Ruxcel](../../../CONTEXT.md). `apply_spec` — единственный путь изменения; blank сортируется последним, а Formula/Error/Link и смешанные ключи дают ValueError.

## Acceptance criteria

- [x] `apply_spec` применяет допустимые totals/style/range изменения атомарно.
- [x] Сортировка сохраняет стабильный порядок и переносит вместе с ячейкой style, Formula и Link relationship.

## Answer

`ExcelTable.apply_spec()` валидирует новый range, headers, имя, totals и sort
keys до изменения Workbook. `SortKey` стабильно сортирует body Table; blank
всегда остаётся последним, а Formula, Error, Link и смешанные типы sort key
отклоняются. При перемещении строки сохраняются её values, styles, formulas,
links и pending patches; totals сериализуется в native Table metadata.
