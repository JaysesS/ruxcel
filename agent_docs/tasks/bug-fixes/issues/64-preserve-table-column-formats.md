# 64. Сохранять column_formats отдельно от прямого Style ячейки

Type: task
Status: resolved
Blocked by: 37, 39, 40, 61

## What to build

Сохранять согласованные [параметры Table](../../excel-engine/issues/35-create-and-read-excel-table.md#answer) при записи и чтении XLSX. Явный `column_formats` задаёт прямой формат ячеек тела при применении. Изменение прямого Style или очистка отдельной ячейки не меняет спецификацию Table.

## Проблема и воспроизведение

На `152bb65` через установленный Python API. Записать в B2 матрицу `[['Name', 'Sum'], ['X', 5]]` с `TableSpec(name='Items', header_first_row=True, column_formats={'Sum':'0.00'})`. После `commit()` и `range('C3:C3').clear()` у `table('Items').spec.column_formats` сохраняется исходное значение, но после открытия `to_bytes()` получается `{}`. Явный `General` теряется и без очистки. В обратном примере при пустом mapping прямое оформление одной C3 как `0.00` превращается после открытия в формат столбца. Проверено на новой Workbook и новой Table в открытой Workbook.

## Ожидаемое поведение и Acceptance criteria

- [x] Сверить пустой mapping, `General`, встроенный и пользовательский форматы, прямое оформление и удаление единственного значения в столбце. Не восстанавливать удалённый direct Style при открытии.
- [x] Проверить создание в новой и открытой Workbook, `apply_spec`, снятие mapping, повторную запись, независимый XML и чтение после сохранения. Сохранить форматы соседних столбцов, других стилей и таблиц.
- [x] Использовать штатные OOXML-данные формата Table. Не вводить частных полей для Ruxcel, не подменять отсутствие формата случайным direct Style. Проверить существующую таблицу, связь с Pivot source и сохранность незатронутых атрибутов при best-effort edit.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

До исправления на установленном пакете упали восемь проверок новой и открытой
Workbook. Оба пути записи пропускали `tableColumn.dataDxfId`, а reader вычислял
mapping по прямому Style ячеек и пропускал `General`.

Writer и patcher теперь связывают столбец с `styleSheet/dxfs/dxf/numFmt`.
Reader восстанавливает mapping только из данных Table. При замене или снятии
формата общий dxf остаётся на месте, остальные свойства копируются для
изменённого столбца. При изменении ширины сохраняются ID, атрибуты и вложенные
элементы оставшихся столбцов. При применении формата меняется только тело.
Смена стиля Table сохраняет прямые правки ячеек и не восстанавливает очищенные.

В установленном wheel CPython 3.14 проверены повторная запись и чтение,
ZIP/XML, встроенный, пользовательский и явный `General`, пустой mapping,
`apply_spec`, отсутствие и нестандартный путь styles part, общий dxf, соседняя
Table и отказ изменения схемы Pivot source. Команда
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'table or pivot or styles_part or source_xf or number_format'`
дала 390 passed. Пройдены Rust-тест `writes_and_updates_table_xml`, cargo fmt
корня и адаптеров, корневой Clippy с `-D warnings`, Ruff и mypy для scripts.
Отдельный Clippy адаптеров с `-D warnings` сообщает о двух прежних
`useless_conversion` в `read_pivots`. Desktop Excel не проверялся.

### Исправления после ревью e88e968

На `c6a8c59` воспроизведены и исправлены четыре случая в 12 новых проверках.
При одновременном расширении и сортировке Table функция в domain применяет
форматы к исходным строкам после валидации, до перестановки. Reader при
открытии возвращает `OSError` для некорректного `dataDxfId` или отсутствующей
записи `dxf`, даже при завышенном `dxfs.count`. Новые `tableColumn` используют
namespace контейнера `tableColumns`. Форматы в `numFmts` и `dxfs` проходят
через кодек Excel Xstring, в том числе для управляющих символов и буквального
`_x0041_`. Проверены XML и повторное открытие с отдельным прямым Style.

На пересобранном wheel CPython 3.14 команда
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'table or pivot or styles_part or source_xf or number_format or spreadsheet_text'`
дала 424 passed. Прошли четыре Rust-теста `table_sort`, один
`writes_and_updates_table_xml`, cargo fmt корня, domain и adapters, корневой
Clippy с `-D warnings`, Ruff и mypy для scripts.
