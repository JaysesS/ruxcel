# 11: Cell formula не предоставляет cached value

Type: task
Status: ready-for-agent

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

## Принятый API

[excel-engine/47 Q2](../../excel-engine/issues/47-public-api-decisions.md#q2--formula-link-и-template-options)
определяет неизменяемый `Formula`. `Cell.formula` возвращает объект с
`expression`, `cached_value` и `has_cached_value`; `None` означает отсутствующий
cache, а `""` — пустой cache. Разрешённые cache-типы: `str | int | float |
bool | ExcelError`.
