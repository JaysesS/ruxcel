# 08: Открытие Workbook из файла в read-only режиме

Type: task
Status: resolved
Blocked by: 07

## What to build

Пользователь может открыть XLSX-файл через `Workbook.open_read()` с той же наблюдаемой моделью, что у bytes-варианта.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила path/bytes I/O и [глоссарий Ruxcel](../../../CONTEXT.md). Публичная семантика path и bytes должна совпадать.

## Acceptance criteria

- [x] `open_read(path)` возвращает ReadWorkbook для валидного XLSX-файла.
- [x] Открытие одного и того же XLSX из path и bytes даёт одинаковый набор листов.

## Answer

`Workbook.open_read(path)` валидирует XLSX через тот же calamine reader, что и
`open_read_bytes()`, и возвращает неизменяемый `ReadWorkbook`.
