# 36: Изменение, totals и сортировка Excel Table

Type: task
Status: ready-for-agent
Blocked by: 35

## What to build

Пользователь может атомарно применить обновлённый TableSpec, настроить totals и стабильно отсортировать body Table.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Excel Table и Range.clear, а также [глоссарий Ruxcel](../../../CONTEXT.md). `apply_spec` — единственный путь изменения; blank сортируется последним, а Formula/Error/Link и смешанные ключи дают ValueError.

## Acceptance criteria

- [ ] `apply_spec` применяет допустимые totals/style/range изменения атомарно.
- [ ] Сортировка сохраняет стабильный порядок и переносит вместе с ячейкой style, Formula и Link relationship.
