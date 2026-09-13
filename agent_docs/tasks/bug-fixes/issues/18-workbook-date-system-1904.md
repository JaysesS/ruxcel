# 18: Workbook reader теряет систему дат 1904

Type: task
Status: resolved

## Reproduction

Открыть валидный XLSX с `workbookPr date1904="1"` и date-formatted numeric
cell через open_read/open_edit; сравнить дату со scan_batches и исходным
значением, затем выполнить edit → save → read.

## Expected result

Workbook и streaming одинаково интерпретируют serial в исходной системе дат;
редактирование сохраняет 1904. Новая Workbook использует 1900, serial 60
системы 1900 остаётся NUMBER согласно спецификации.

## Actual result

До исправления `WorkbookState` не хранил date system; reader и patcher всегда
использовали epoch 1900, а streaming обрабатывался отдельно.

## Acceptance criteria

- [x] Проверены обе системы через read/edit/streaming, no-op и изменённый save.
- [x] Исходная система сохраняется, даты не сдвигаются на 1462 дня.
- [x] Используется валидный fixture; ожидания независимы от Ruxcel round-trip.

## Notes

Вопрос владельцу не нужен: поведение задано Date system в spec и CONTEXT.
Точность долей секунды и перенос суток остаются в [07](07-datetime-serial-rounding-carry.md).

Streaming-разбор восстановлен в [22](22-scan-batches-returns-no-rows.md);
его date/datetime regression использует тот же 1904 fixture.

## Progress

Reader и edit-patcher сохраняют исходную систему дат; streaming доступен после
[22](22-scan-batches-returns-no-rows.md).

## Answer

Date system хранится в Workbook state. Reader, writer, edit-patcher и streaming
используют один converter; новые Workbook по-прежнему используют 1900.

## Checks

- `make lint` — passed.
- e2e установленного wheel без кэша:
  `opened_workbook_preserves_date_1904` и
  `reader_rounds_datetime_microseconds_across_day_boundary`,
  `scan_batches_reads_date_systems` — passed.
- `make test` прерван после 1:06: fixture до выполнения tests завис при
  подготовке type-check environment; assertion failures не получены.
