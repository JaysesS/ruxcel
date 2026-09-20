# 07: Округление Excel serial datetime создаёт 24-й час

Type: task
Status: resolved

## Reproduction

Открыть XLSX, где значение ячейки с datetime format имеет дробную часть,
округляющуюся до 86_400 секунд.

## Expected result

Значение переносится на следующие сутки и возвращает корректный Python
`datetime`.

## Actual result

`serial_to_datetime` вычисляет час из `86_400`, получая `24`, без переноса дня.

## Acceptance criteria

- [x] Переполнение секунд переносится на следующий календарный день.
- [x] Проверены значения непосредственно до и после границы суток.
- [x] Serial `60` остаётся raw number согласно контракту Date system.

## Уточнение приёмки 2026-09-11

- [x] Доли секунды округляются до микросекунд, а не целой секунды.
- [x] Перенос суток согласован со streaming; см. `serial_to_datetime`.
- [x] Проверены обе стороны границы суток без hour=24.

Поддержка epoch 1904 выделена в [18](18-workbook-date-system-1904.md).

## Answer

Общий конвертер reader и streaming округляет дробную часть serial до
микросекунд и переносит переполнение на следующий календарный день. Serial `60`
по-прежнему возвращается как NUMBER.

## Checks

- `make lint`
- `make test` (известные несвязанные падения установленных сценариев)
- Изолированная установленная wheel:
  `test_reader_rounds_datetime_microseconds_across_day_boundary`
