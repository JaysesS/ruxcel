# 84. Учитывать часовой пояс Workbook для timestamp из DataFrame

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Применять существующее правило Workbook для datetime к timestamp табличного ввода. Naive datetime считается UTC. Aware datetime задаёт момент времени. Значение времени должно совпадать с обычным вводом. Согласование формата ячеек при batch-записи выделено в [86](86-batch-date-formats.md). См. [даты](../../excel-engine/issues/18-date-and-datetime-values.md) и [настройки](../../excel-engine/issues/43-workbook-defaults.md).

## Проблема и воспроизведение

На `15f43f1` через установленный Python API. В новой книге с `WorkbookDefaults(timezone="Europe/Moscow")` записать `moment = datetime(2026, 1, 1, 22, tzinfo=UTC)` через `write('A1', datetime=moment)`, `write_matrix('A2', [[moment]])` и `write_dataframe('A3', pyarrow.table({'ts': [moment]}))`. A1 и A2 содержат 2 января 01:00, а A4 после заголовка содержит 1 января 22:00. Это видно сразу и после `to_bytes()` с повторным открытием. При UTC пути совпадают.

При сдвиге `datetime(9999, 12, 31, 22)` в московский часовой пояс
обычный вызов даёт `OverflowError`, матрица сообщает об ошибке числового
типа, а DataFrame заменяет данные. Массив Arrow с timestamp
253402300800 секунд от эпохи UTC даёт год 10000 и оставляет записанный
заголовок. Все три случая относятся к проверке преобразования datetime
до изменения книги.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить UTC и другой пояс книги, переход через полночь и сезонный сдвиг, timestamp с поясом и без него, сохранность пропусков и существующую точность на поддержанных единицах. Сопоставить scalar и matrix с PyArrow, pandas и Polars в пределах поддерживаемых входов.
- [ ] Проверить видимые типы и значения сразу, после commit, в XLSX и при обычном и потоковом чтении. Сверить ZIP/XML, шаблон или открытую книгу для действующих defaults и отсутствие частичной записи при выходе за поддержанный диапазон. Не менять публичные сигнатуры, независимость IR и поведение типа date.
- [ ] При выходе за диапазон представимого datetime до или после сдвига возвращать `ValueError` с именем операции и доступным контекстом, до записи заголовков или части блока. Сверить scalar, matrix и DataFrame на одном граничном значении. Неверный тип аргумента должен по-прежнему давать `TypeError`.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
