# 12: Запись text в Cell

Type: task
Status: resolved
Blocked by: 10

## What to build

Пользователь может записать текст в Cell нового Workbook через `worksheet.write(address, text=...)`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила semantic aliases и [глоссарий Ruxcel](../../../CONTEXT.md). `write` принимает ровно один semantic alias; отсутствие или конфликт aliases — TypeError.

## Acceptance criteria

- [x] `write(..., text=...)` записывает текст в указанную ячейку.
- [x] Передача отсутствующего либо конфликтующих semantic aliases завершается TypeError.

## Answer

`Worksheet.write(address, text=...)` записывает text в логическое состояние Workbook; отсутствие `text` и неизвестный конфликтующий alias дают `TypeError` на публичной границе.
