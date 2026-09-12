# 08: Открытие Workbook из файла в read-only режиме

Type: task
Status: resolved

## What to build

Пользователь может открыть XLSX-файл через `Workbook.open_read()` с той же наблюдаемой моделью, что у bytes-варианта.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила path/bytes I/O и [глоссарий Ruxcel](../../../CONTEXT.md). Публичная семантика path и bytes должна совпадать.

## Acceptance criteria

- [ ] `open_read(path)` возвращает ReadWorkbook для валидного XLSX-файла.
- [ ] Открытие одного и того же XLSX из path и bytes даёт одинаковый набор листов.

## Предыдущая реализация

`Workbook.open_read(path)` валидирует XLSX через тот же calamine reader, что и
`open_read_bytes()`, и возвращает неизменяемый `ReadWorkbook`.

## Аудит 2026-09-11

Path-open использует то же read-only состояние, что и bytes-вариант; mutation
через полученный Worksheet отклоняется до изменения состояния.

## Answer

`open_read(path)` возвращает `ReadWorkbook` с той же read-only семантикой, что
`open_read_bytes()`; защита завершена в
[bug-fixes/10](../../bug-fixes/issues/10-read-workbook-allows-mutation.md).
