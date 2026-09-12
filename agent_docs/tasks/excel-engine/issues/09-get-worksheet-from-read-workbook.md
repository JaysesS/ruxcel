# 09: Получение Worksheet из ReadWorkbook

Type: task
Status: resolved

## What to build

Пользователь может выбрать явно названный Worksheet в ReadWorkbook и получает понятную ошибку для отсутствующего листа.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Workbook и ячейки», и [глоссарий Ruxcel](../../../CONTEXT.md). Не вводить active sheet или неявный выбор листа.

## Acceptance criteria

- [ ] ReadWorkbook предоставляет доступ к существующему Worksheet по имени.
- [ ] Запрос несуществующего имени завершается диагностируемой публичной ошибкой.

## Предыдущая реализация

`ReadWorkbook.worksheet(name)` возвращает именованный `Worksheet`; отсутствие
листа завершается диагностируемым `ValueError`.

## Аудит 2026-09-11

Поиск листа реализован; возвращаемый Worksheet сохраняет read-only семантику
ReadWorkbook.

## Answer

`ReadWorkbook.worksheet(name)` сохраняет понятную ошибку отсутствующего листа
и не допускает mutation; защита завершена в
[bug-fixes/10](../../bug-fixes/issues/10-read-workbook-allows-mutation.md).
