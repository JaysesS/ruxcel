# 08: Открытие Workbook из файла в read-only режиме

Type: task
Status: ready-for-agent
Blocked by: 07, bug-fixes/10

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

Path-open реализован, но Worksheet из ReadWorkbook допускает mutation (src/lib.rs:3141).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.
