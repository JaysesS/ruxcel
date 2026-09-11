# 28: Range и запись row/column/matrix

Type: task
Status: resolved
Blocked by: 20, 24

## What to build

Пользователь может записать строки, колонки и матрицы через Range API, а библиотека фиксирует входные данные на момент вызова.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), раздел «Range и массовая запись», и [глоссарий Ruxcel](../../../CONTEXT.md). Batch-операции создают один WriteBlock, сохраняют порядок вызовов и не должны зависеть от последующей мутации пользовательского ввода.

## Acceptance criteria

- [x] `write_row`, `write_column` и `write_matrix` создают ожидаемые ячейки после round-trip.
- [x] Последующая мутация переданного списка не меняет запланированный результат.

## Answer

`Worksheet.write_row()`, `write_column()` и `write_matrix()` фиксируют входные scalar-значения при вызове, валидируют matrix и сериализуют их через Workbook IR.
