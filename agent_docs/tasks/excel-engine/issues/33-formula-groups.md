# 33: Formula groups

Type: task
Status: resolved
Blocked by: 19, 21

## What to build

Пользователь может безопасно читать и изменять shared, array и dynamic/spill Formula groups согласно их Excel-ограничениям.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Formula group и [глоссарий Ruxcel](../../../CONTEXT.md). Formula metadata читается лениво; shared formulas materialize при правке, array очищается только целиком, spill меняется только через anchor.

## Acceptance criteria

- [x] Нарушающее границы array/spill изменение завершается ValueError до изменения Workbook.
- [x] Допустимая операция сохраняет корректное Formula group поведение после round-trip.

## Answer

Formula group metadata лениво читается из OOXML. Shared formulas materialize в
обычные formulas при изменении; array разрешает только `Range.clear()` полного
диапазона, а spill — изменение или clear только anchor. Нарушающие операции
отклоняются до изменения Workbook.
