# 64. Сохранять column_formats отдельно от прямого Style ячейки

Type: task
Status: ready-for-agent
Blocked by: 37, 39, 40, 61

## What to build

Сохранять согласованные [параметры Table](../../excel-engine/issues/35-create-and-read-excel-table.md#answer) при записи и чтении XLSX. Явный `column_formats` задаёт прямой формат ячеек тела при применении. Изменение прямого Style или очистка отдельной ячейки не меняет спецификацию Table.

## Проблема и воспроизведение

На `152bb65` через установленный Python API. Записать в B2 матрицу `[['Name', 'Sum'], ['X', 5]]` с `TableSpec(name='Items', header_first_row=True, column_formats={'Sum':'0.00'})`. После `commit()` и `range('C3:C3').clear()` у `table('Items').spec.column_formats` сохраняется исходное значение, но после открытия `to_bytes()` получается `{}`. Явный `General` теряется и без очистки. В обратном примере при пустом mapping прямое оформление одной C3 как `0.00` превращается после открытия в формат столбца. Проверено на новой Workbook и новой Table в открытой Workbook.

## Ожидаемое поведение и Acceptance criteria

- [ ] Сверить пустой mapping, `General`, встроенный и пользовательский форматы, прямое оформление и удаление единственного значения в столбце. Не восстанавливать удалённый direct Style при открытии.
- [ ] Проверить создание в новой и открытой Workbook, `apply_spec`, снятие mapping, повторную запись, независимый XML и чтение после сохранения. Сохранить форматы соседних столбцов, других стилей и таблиц.
- [ ] Использовать штатные OOXML-данные формата Table. Не вводить частных полей для Ruxcel, не подменять отсутствие формата случайным direct Style. Проверить существующую таблицу, связь с Pivot source и сохранность незатронутых атрибутов при best-effort edit.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
