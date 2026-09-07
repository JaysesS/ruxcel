# 33: Formula groups

Type: task
Status: ready-for-agent
Blocked by: 19, 21

## What to build

Пользователь может безопасно читать и изменять shared, array и dynamic/spill Formula groups согласно их Excel-ограничениям.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Formula group и [глоссарий Ruxcel](../../../CONTEXT.md). Formula metadata читается лениво; shared formulas materialize при правке, array очищается только целиком, spill меняется только через anchor.

## Acceptance criteria

- [ ] Нарушающее границы array/spill изменение завершается ValueError до изменения Workbook.
- [ ] Допустимая операция сохраняет корректное Formula group поведение после round-trip.
