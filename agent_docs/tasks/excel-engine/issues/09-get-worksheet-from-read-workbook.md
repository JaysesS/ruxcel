# 09: Получение Worksheet из ReadWorkbook

Type: task
Status: resolved
Blocked by: 08

## What to build

Пользователь может выбрать явно названный Worksheet в ReadWorkbook и получает понятную ошибку для отсутствующего листа.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Workbook и ячейки», и [глоссарий Ruxcel](../../../CONTEXT.md). Не вводить active sheet или неявный выбор листа.

## Acceptance criteria

- [x] ReadWorkbook предоставляет доступ к существующему Worksheet по имени.
- [x] Запрос несуществующего имени завершается диагностируемой публичной ошибкой.

## Answer

`ReadWorkbook.worksheet(name)` возвращает именованный `Worksheet`; отсутствие
листа завершается диагностируемым `ValueError`.
