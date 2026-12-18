# 84. Учитывать часовой пояс Workbook для timestamp из DataFrame

Type: task
Status: claimed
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

- [x] Проверить UTC и другой пояс книги, переход через полночь и сезонный сдвиг, timestamp с поясом и без него, сохранность пропусков и существующую точность на поддержанных единицах. Сопоставить scalar и matrix с PyArrow, pandas и Polars в пределах поддерживаемых входов.
- [x] Проверить видимые типы и значения сразу, после commit, в XLSX и при обычном и потоковом чтении. Сверить ZIP/XML, шаблон или открытую книгу для действующих defaults и отсутствие частичной записи при выходе за поддержанный диапазон. Не менять публичные сигнатуры, независимость IR и поведение типа date.
- [x] При выходе за диапазон представимого datetime до или после сдвига возвращать `ValueError` с именем операции и доступным контекстом, до записи заголовков или части блока. Сверить scalar, matrix и DataFrame на одном граничном значении. Неверный тип аргумента должен по-прежнему давать `TypeError`.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При повторной проверке на `851b823` выявлено расхождение для столбцов
с часовым поясом. Момент 253402300799 секунд от эпохи UTC соответствует
году 10000 в Asia/Tokyo, а −62135596800 секунд соответствует году 0 в
America/New_York. Одиночная запись и pandas object отклоняли такие
значения. Типизированные столбцы PyArrow, pandas и Polars заменяли данные
на листе, хотя исходный местный год вне допустимого диапазона.

## Answer

На установленной сборке `15f43f1` расходились 6 из 9 примеров времени.
Адаптер разбирал timestamp в UTC и пропускал перевод в пояс Workbook.
У matrix ошибка сдвига терялась при попытке прочитать значение как число.

В `src/lib.rs` адаптер получает один `ZoneInfo` на таблицу для пояса книги,
отличного от UTC. При разборе Arrow в Rust для каждого непустого timestamp
в этом случае вызывается `ZoneInfo.fromutc` с теми же правилами часового
пояса, что у обычного ввода. Данные по-прежнему поступают через Arrow C
Data Interface и записываются одним блоком без отдельных вызовов
`Worksheet.write`. Сохранены обработка date, пропуски и точность до
микросекунд, включая округление отрицательных наносекунд вниз.

Годы вне 1–9999, переполнение единиц и выход за диапазон при сдвиге
отклоняются до изменения Workbook. `ValueError` содержит операцию, лист
и адрес. Проверены обе границы для scalar, matrix и DataFrame, неверный
тип, выход за диапазон у pandas.Timestamp и ошибка во втором пакете Arrow.
Форматы batch остаются в [86](86-batch-date-formats.md).

На `7aa3592` подтверждены оба случая из Comments для PyArrow, pandas
и Polars. Для первых и последних суток диапазона UTC теперь проверяется
также местный год в исходном поясе Arrow. В остальные дни смещение
меньше суток не может вывести год за границы. Время в поясе книги
по-прежнему определяется по исходному моменту UTC. Для Asia/Tokyo,
America/New_York, +05:30 и −03:30 проверены соседние секунды по обе
стороны границы. Неизвестный пояс на границе даёт `ValueError`
с операцией, листом и адресом до изменения данных.

После ревью дополнительно воспроизведены и устранены расхождения
на границах диапазона и в пропущенном часу при смене времени.
Для scalar и matrix обычный Python datetime собирается из полей до
микросекунд с исходными tzinfo и fold. Перевод через UTC проверяет
промежуточный год даже при совпадении зон. В Нью-Йорке 8 марта 2026 года
02:30 даёт 03:30 при fold=0 и 01:30 при fold=1. Значения на обеих границах
диапазона наносекунд pandas переводятся без переполнения.

До передачи pandas DataFrame в Arrow адаптер проверяет годы datetime
в столбцах `object` и в `Categorical` с категориями типа `object`.
Иначе Arrow может подменить год на 1972. Проверяются только значения
строк, поэтому пропуски и неиспользуемые категории не вызывают отказа.
Проверены годы 0, 10000 и 292277026596, сохранность данных при отказе,
пропуски и повторяющиеся имена. Ошибка типа при передаче date в
`write(datetime=...)` теперь содержит лист и адрес.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 совпали 9 из 9
сценариев `bash target/ruxcel-b84.sh`. Все 10 проверок
`bash target/ruxcel-b84edge.sh` дали ожидаемый отказ с сохранением данных.
В installed e2e проверены PyArrow Table и RecordBatch, pandas, Polars,
UTC, Москва и зимнее и летнее время Нью-Йорка, Template, единицы
s/ms/us/ns, dictionary, commit, ZIP/XML, обычное и потоковое чтение.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'timestamp or datetime or dataframe or arrow or pandas or polars or batch_writes_common_scalar_values or numpy_matrix or nullable or missing_scalar'
target/ruxcel-check/bin/python -m mypy --strict tests/e2e/installed/workbook.py
target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py
cargo fmt -- --check
cargo clippy --locked --offline --all-targets -- -D warnings
```

После доработки прошли 168 тестов, mypy, Ruff, форматирование Rust и Clippy.
Дополнительно повторены `bash target/ruxcel-b84aware.sh` (4 случая),
`bash target/ruxcel-b84ns.sh` (2 случая) и `bash target/ruxcel-b84pd.sh`
(6 случаев). В `bash target/ruxcel-b84cat.sh` оба примера с недопустимой
категорией в данных сохранили исходный заголовок после `ValueError`.
Оба примера без неё в данных записаны успешно.
