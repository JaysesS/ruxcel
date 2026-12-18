# 76. Указывать операцию и координаты в ошибках адресов и размеров

Type: task
Status: resolved
Blocked by: 59

## What to build

Согласовать диагностику публичных методов Worksheet, принимающих A1 или диапазон, включая валидацию размера записываемого блока. При некорректном вводе сохранять исходную операцию, Worksheet и переданный адрес или диапазон.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. На листе `Data` вызов `write('XFE1', number=1)` выдаёт `cell: invalid address: XFE1`. Для `range('A1:A0')` и `fill_range('A1:A0',2)` получаем `cell: invalid address: A0`. Непрямоугольная `write_matrix('A1',[[1],[2,3]])` сообщает только `write_matrix: matrix must be rectangular`. Теряются имя операции, лист и исходный диапазон.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить `cell`, `range`, `write`, `fill_range`, `merge`, `unmerge`, `add_table` и batch-операции с неверными адресами и диапазонами, включая смежные вызовы того же валидатора. Проверить выход блока за границы листа и непрямоугольную матрицу.
- [x] Проверить контекст без дублирования имени внутреннего метода и исходные типы ошибок. Сверить отсутствие частичной записи и сохранность уже отложенных значений в обоих режимах Workbook. Не расширять допустимую грамматику.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `cac84fd` воспроизведены потеря контекста и подмена
операции внутренними `cell` и `merge`. Теперь PyO3 при отказе разбора указывает
исходный вызов и весь ввод, например `fill_range: Data!A1:A0: invalid range`.
Грамматика A1 осталась прежней. Для `merge` и `unmerge` domain возвращает
причину отказа, имя операции добавляется при формировании `ValueError`.

Контекст сохранён для непрямоугольной матрицы, пустых данных Table, одномерного
буфера, DataFrame без колонок и превышения лимита `fill_range`. Прямой
`Range.fill` сохранил точный текст [решения 17](17-range-fill-limit.md).
При выходе блока за границы листа сообщение уже содержало все координаты.

В `test_worksheet_reports_invalid_coordinates` проверены 12 методов Worksheet,
включая `set_named_style`, и 26 сценариев в каждом из двух режимов Workbook.
Значения отложенной записи и соседней ячейки сверены сразу после отказа и после
`commit()` с повторным открытием bytes. Независимо проверены отношения частей
ZIP, полный список ячеек XML и отсутствие добавленных merge и Table.
Отдельно в памяти на листе `Данные 1` проверены 192 сообщения `ValueError`,
24 отказа `TypeError` для нестрокового адреса, защита 10 методов записи
ReadWorkbook и отказы `merge` при пересечении с существующим объединением и с Table.

### Проверки на CPython 3.14 после пересборки и установки wheel

- `python -m pytest -q tests/e2e/installed/workbook.py -k 'worksheet_reports_invalid_coordinates or write_reports_operation or merge or fill or worksheet_named_style or worksheet_applies_named_styles or worksheet_missing_named_style or nonfinite_numbers or worksheet_batch or worksheet_writes_arrow or worksheet_reports_missing_dataframe or worksheet_rejects_dataframe or worksheet_rejects_unsupported or worksheet_writes_two_dimensional or worksheet_writes_numpy or excel_table_rejects_row_overflow or excel_table_rejects_invalid_headers or workbook_opens_read_only'` — 201 passed.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline --lib -- limits::tests operations::tests::merge` — 3 passed.
- `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings` прошли в корне и для `src/domain`. Расширение проверено через установленный wheel, `ruff-check` для `tests/e2e/installed/workbook.py` прошёл.

### После ревью `adda0a7`

Четыре ветки `prepare_table` подставляли `add_table` независимо от вызывающего
метода. Теперь при пересечении с merge или Table и при неверных `totals`,
`column_formats` или имени сообщение содержит исходную операцию и координаты.
Правила имён не менялись. При сдвиге заголовка `add_table` сообщает причину
отказа без второго префикса `insert_rows`. Текст прямого `insert_rows` сохранён.

Для всех 12 методов проверка типа координат отложена до получения имени
листа. Нестроковый ввод вызывает `TypeError` с операцией, параметром и листом
без вызова `str` или `repr`. Для подклассов `str` используется исходная строка.
Сигнатуры и docstrings всех 12 методов сверены с установленным `4f4c5ad`,
изменений нет. Stubs не менялись.

После пересборки wheel на CPython 3.14 прошли 410 тестов. К предыдущей
выборке `-k` добавлены `or worksheet_reports_non_string_coordinates or worksheet_uses_original_coordinates or table_creation_reports_operation or insert_rows or add_table`.
В обоих режимах проверены 36 отказов Table с сопоставлением XML и 24 отказа
для нестроковых координат с отложенной записью. Отдельно в памяти проверены
именованные аргументы, подклассы `str`, сдвиг при занятой `B1048576`,
`ExcelTable.top_left`, `Range.merge`, `Range.unmerge` и защита ReadWorkbook.
`cargo fmt -- --check`, `cargo clippy --locked --offline --all-targets -- -D warnings`
и `ruff-check` прошли.
