# 11: Cell formula не предоставляет cached value

Type: task
Status: needs-info
Blocked by: excel-engine/47

## Reproduction

Открыть XLSX с formula, у которой OOXML содержит cached `<v>`, затем обратиться
к `cell.formula`.

## Expected result

Согласно Excel Engine spec, typed formula предоставляет expression,
`cached_value` и `has_cached_value`; cache может отсутствовать или быть
устаревшим.

## Actual result

`Cell.formula` возвращает только строку expression. `cached_value` и
`has_cached_value` есть лишь у `BatchCell`, хотя это не заменяет Cell API.

## Acceptance criteria

- [ ] Formula value в Cell предоставляет expression, `cached_value` и
  `has_cached_value`.
- [ ] Cached value сохраняет distinction между отсутствующим и пустым значением.
- [ ] Регрессии покрывают formula с cache и без него.

## Blocking question

[excel-engine/47, Q2 — Formula API](../../excel-engine/issues/47-public-api-decisions.md#q2--formula-link-и-template-options).
Expression/cache обязательны; ответ определяет публичный объект и тип cache.
После ответа дополнить regression-примеры без повторного выбора scope.

## Ответы, необходимые для закрытия задачи

- [47 Q2 — Formula/Link/Template](../../excel-engine/issues/47-public-api-decisions.md#q2--formula-link-и-template-options).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
