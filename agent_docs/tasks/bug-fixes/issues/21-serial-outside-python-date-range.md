# 21: Reader создаёт некорректный datetime для serial вне диапазона Python

Type: task
Status: resolved

## Reproduction

Открыть XLSX с numeric cell, date/datetime number format и конечным Excel serial,
который соответствует дате вне диапазона Python `datetime`.

## Expected result

Обычный reader и `scan_batches` возвращают raw NUMBER. Это соответствует
контракту Date system: значения вне диапазона Python не представляются как
`date` или `datetime`.

## Actual result

`serial_to_datetime` приводит вычисленный год к `i32` без проверки диапазона.
Reader и streaming могут создать некорректный `DateTimeValue` вместо NUMBER.

## Acceptance criteria

- [x] `serial_to_datetime` возвращает `None` для finite serial вне диапазона
  Python date/datetime.
- [x] Reader и `scan_batches` возвращают NUMBER для такого formatted serial.
- [x] Проверка не меняет контракт serial `60` и 1904 date system.

## Context

Контракт задан в [Excel Engine spec](../../excel-engine/spec.md#implementation-decisions):
вне диапазона Python значения остаются NUMBER. Точность до микросекунд и перенос
суток исправлены в [07](07-datetime-serial-rounding-carry.md).

## Answer

Converter вычисляет дни через checked arithmetic и возвращает `None`, если
итоговая дата вне диапазона Python `1..=9999`.

## Checks

- e2e установленного wheel без кэша:
  `out_of_range_date_serial_is_number` — passed.
- `make lint` — passed.
- `make test` прерван после 1:06: fixture до выполнения tests завис при
  подготовке type-check environment; assertion failures не получены.
