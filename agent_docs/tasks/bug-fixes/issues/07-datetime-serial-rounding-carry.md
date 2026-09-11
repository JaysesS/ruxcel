# 07: Округление Excel serial datetime создаёт 24-й час

Type: task
Status: ready-for-agent

## Reproduction

Открыть XLSX, где значение ячейки с datetime format имеет дробную часть,
округляющуюся до 86_400 секунд.

## Expected result

Значение переносится на следующие сутки и возвращает корректный Python
`datetime`.

## Actual result

`serial_to_datetime` вычисляет час из `86_400`, получая `24`, без переноса дня.

## Acceptance criteria

- [ ] Переполнение секунд переносится на следующий календарный день.
- [ ] Проверены значения непосредственно до и после границы суток.
- [ ] Serial `60` остаётся raw number согласно контракту Date system.
