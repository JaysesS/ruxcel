# 14: Запись и чтение number

Type: task
Status: resolved
Blocked by: 13

## What to build

Пользователь может записать numeric value и после сохранения прочитать его raw string-представление.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила scalar mapping и [глоссарий Ruxcel](../../../CONTEXT.md). Числа с более чем 15 значащими цифрами, NaN и infinity должны следовать установленному контракту, а не неявно превращаться в text.

## Acceptance criteria

- [ ] `write(..., number=...)` сохраняет число как Excel number.
- [ ] После bytes round-trip `cell.value` даёт согласованное строковое представление числа.

## Answer

`number` хранится отдельно от text и записывается как Excel number; `cell.value` возвращает его строковое представление и после bytes round-trip.
