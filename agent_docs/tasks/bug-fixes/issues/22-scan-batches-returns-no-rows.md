# 22: scan_batches не возвращает строки корректного XLSX

Type: task
Status: ready-for-agent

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

- [ ] Корректный созданный XLSX даёт непустой поток RowBatch.
- [ ] Existing regression tests для gaps, metadata и formula проходят.
- [ ] Date/datetime serial в streaming используют тот же контракт, что reader.

## Context

`xml_batch_cell` уже использует `serial_to_datetime`; перенос суток и точность
микросекунд исправлены в [07](07-datetime-serial-rounding-carry.md).
