# 17: Лимит materialized-ячеек для Range.fill

Type: grilling
Status: resolved

## Goal

Определить публичный ресурсный предел одной операции `Range.fill` в v1.

## Known facts

- Полный диапазон Worksheet содержит более 17 миллиардов ячеек.
- Текущий `Range.fill` materialize промежуточную матрицу до проверки размера.
- `LoadLimits` защищает загрузку XLSX, но не размер write-операции.

## Blocking question

### Q1 — Лимит fill

- Какое максимальное число materialized-ячеек допускает одна `Range.fill`
  операция до `ValueError`?

## Recommendation

Начать с 1_000_000 ячеек; изменить предел можно только после benchmark-а
памяти и времени.

## Answer

Одна операция `Range.fill` может materialize не более `1_000_000` ячеек.
Превышение завершается `ValueError` с текстом
`Range.fill: range exceeds 1000000-cell limit` до аллокации.

## Exit criteria

- Лимит и текст ошибки зафиксированы.
- [06 — Range.fill](06-range-fill-resource-limits.md) может быть реализована.
