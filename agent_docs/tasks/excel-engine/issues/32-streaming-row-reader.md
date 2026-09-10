# 32: Streaming row reader

Type: task
Status: resolved
Blocked by: 20

## What to build

Пользователь может читать большой XLSX как закрываемый поток прямоугольных `RowBatch` с неизменяемыми `BatchCell`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Streaming row batches и [глоссарий Ruxcel](../../../CONTEXT.md). Поток не строит Workbook IR; blank gaps сохраняются, trailing blank rows не выдаются, а Link требует `BatchConfig.metadata=True`.

## Acceptance criteria

- [x] `scan_batches` выдаёт RowBatch в заданных row/column границах и закрывает источник context manager-ом.
- [x] Режимы metadata=False/True различают TEXT и LINK по контракту.

## Answer

`scan_batches()` создаёт закрываемый поток `RowBatch` с read-only `BatchCell`.
