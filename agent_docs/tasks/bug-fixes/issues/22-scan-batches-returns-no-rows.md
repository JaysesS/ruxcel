# 22: scan_batches не возвращает строки корректного XLSX

Type: task
Status: resolved

## Reproduction

Создать Workbook с заполненными ячейками и вызвать `scan_batches` по bytes или
пути. Сценарии `test_scan_batches_preserves_gaps_and_link_metadata` и
`test_scan_batches_reads_formula_and_closes_early` возвращают пустой iterator.

## Expected result

Streaming reader возвращает RowBatch с существующими строками, включая даты и
datetime, и сохраняет gaps и metadata согласно публичному контракту.

## Actual result

`scan_batches` завершает поток до первой строки; это не позволяет проверить
shared `serial_to_datetime` в streaming пути задачи 07.

## Acceptance criteria

- [x] Корректный созданный XLSX даёт непустой поток RowBatch.
- [x] Existing regression tests для gaps, metadata и formula проходят.
- [x] Date/datetime serial в streaming используют тот же контракт, что reader.

## Context

`xml_batch_cell` уже использует `serial_to_datetime`; перенос суток и точность
микросекунд исправлены в [07](07-datetime-serial-rounding-carry.md).

## Answer

`BatchConfig` хранит границы колонок 0-based; scanner применял их как 1-based.
Он теперь включает обе границы и не выдаёт строки до `start_row`.

## Checks

- e2e установленного wheel без кэша:
  `scan_batches_preserves_gaps_and_link_metadata` и
  `scan_batches_reads_formula_and_closes_early`,
  `scan_batches_reads_date_systems` — passed.
- `make lint` — passed.
- `make test` прерван после 1:09: fixture до выполнения tests завис при
  подготовке type-check environment; assertion failures не получены.
