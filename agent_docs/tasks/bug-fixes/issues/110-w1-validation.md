# 110. Отклонять неполный datetime и останавливать затронутые пары W1

Type: task
Status: resolved
Blocked by: benchmarks/04, benchmarks/08

## Context

При независимом ревью [W1](../../../../benchmarks/README.md) найдены две
ошибки проверки. В формате yyyy-dd hh:mm:ss минуты могут быть приняты
за месяц. При неверном результате Ruxcel в первой паре --all-pairs
переходит к следующей с тем же wheel.

## Acceptance criteria

- [x] При неизменном serial и удалении только месяца из формата mixed
  независимая проверка отклоняет файл с адресом ячейки.
- [x] После incorrect от Ruxcel запись сохраняется и вторая пара
  не запускается. Отдельная ошибка другой библиотеки не блокирует вторую пару.
- [x] Малые контроли обеих пар проходят, результаты сравнения воспроизводятся.

## Answer

19 декабря · Обе ошибки сначала воспроизведены. Поле времени теперь
исключается перед проверкой календарной части формата. Ошибка данных
Ruxcel сохраняется в raw, отдельный код завершения 3 останавливает обе пары.
Обычный сбой одной пары по-прежнему допускает запуск второй. Пройдено
63 проверки командой `PYTHONPATH=benchmarks python -m pytest -q benchmarks/tests scripts/test_check_release.py`.
Выполнены контрольные серии [openpyxl](../../../../benchmarks/results/w1-validation-confirmed-openpyxl/summary.md)
и [XlsxWriter](../../../../benchmarks/results/w1-validation-confirmed-xlsxwriter/summary.md)
с --all-pairs --check на исходной сборке. Все 44 записи, включая подготовку
входов, корректны. Повторный --report по исходным основным series воспроизвёл
[сводку](../../../../benchmarks/results/w1-baseline.md) с SHA-256
`e9aa230807db32fe61150d8f5dcb622e09a638059271928dabc92dc9976d635e`.
Новые файлы итогового W1 пройдут усиленную проверку.
