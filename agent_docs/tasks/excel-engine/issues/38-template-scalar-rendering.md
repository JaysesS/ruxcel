# 38: Template scalar rendering

Type: task
Status: resolved
Blocked by: 20, 24, 21

## What to build

Пользователь может скомпилировать неизменяемый Template и отрендерить независимый Workbook с typed replacement, interpolation и dotted paths.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Template и [глоссарий Ruxcel](../../../CONTEXT.md). Единственный placeholder даёт typed Excel value; interpolation имеет заданные правила для None/bool/date; Formula placeholders по умолчанию выключены.

## Acceptance criteria

- [x] Template render возвращает независимый Workbook с корректными scalar replacements и interpolation.
- [x] Отсутствующий path и malformed placeholder дают ValueError, а лишние context keys игнорируются.

## Answer

`Template.compile()` сохраняет immutable snapshot Workbook IR, а `render()`
возвращает независимую Workbook. Поддержаны `root` dotted paths, typed scalar
replacement, text interpolation, escaped braces, ISO datetime и ValueError для
missing/malformed placeholders. Formula cells не меняются по умолчанию.
