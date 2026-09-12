# 18: Workbook reader теряет систему дат 1904

Type: task
Status: claimed
Blocked by: 22

## Reproduction

Открыть валидный XLSX с `workbookPr date1904="1"` и date-formatted numeric
cell через open_read/open_edit; сравнить дату со scan_batches и исходным
значением, затем выполнить edit → save → read.

## Expected result

Workbook и streaming одинаково интерпретируют serial в исходной системе дат;
редактирование сохраняет 1904. Новая Workbook использует 1900, serial 60
системы 1900 остаётся NUMBER согласно спецификации.

## Actual result

Статическая проверка 2026-09-11: `WorkbookState` не хранит date system;
`from_xlsx` вызывает `serial_to_datetime` с epoch 1900 (`src/lib.rs:2064`,
`:5817`). Streaming читает date1904 отдельно (`:4639`).

## Acceptance criteria

- [ ] Проверены обе системы через read/edit/streaming, no-op и изменённый save.
- [ ] Исходная система сохраняется, даты не сдвигаются на 1462 дня.
- [ ] Используется валидный fixture; ожидания независимы от Ruxcel round-trip.

## Notes

Вопрос владельцу не нужен: поведение задано Date system в spec и CONTEXT.
Точность долей секунды и перенос суток остаются в [07](07-datetime-serial-rounding-carry.md).

Проверка streaming перенесена в [22](22-scan-batches-returns-no-rows.md):
на валидном 1904 fixture `scan_batches` не возвращает строк и не даёт принять
этот пункт до исправления базового streaming defect.

## Progress

Reader и edit-patcher сохраняют исходную систему дат; streaming ожидает [22].

## Checks

- `make lint` — passed.
- e2e установленного wheel без кэша:
  `opened_workbook_preserves_date_1904` и
  `reader_rounds_datetime_microseconds_across_day_boundary` — passed.
- `make test` прерван после 1:36: fixture до выполнения tests завис при
  подготовке type-check environment; assertion failures не получены.
