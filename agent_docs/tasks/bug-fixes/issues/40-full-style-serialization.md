# 40. Сохранить полный прямой Style и оформление пустых ячеек

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Сохранить прямой Style всех поддерживаемых частей, включая ячейки без значения, при создании и редактировании.

## Проблема и воспроизведение

На `9195508` через установленный Python API. `test_worksheet_round_trips_full_direct_style_and_formula_cache` получает Calibri вместо Arial после создания и редактирования. Один `set_style` с форматом `0.00` на незаполненной A1:A1 даёт `<sheetData/>` и `General` после чтения.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить font, fill, border, alignment и number format в XML и при повторном открытии.
- [ ] Проверить стилизованный Blank и сохранение Style при замене значения, включая semantic format. Проверка cache выделена в 41.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Проверка из [57](57-range-style-materialization.md) на `2b8bf17`. В открытой книге A1 = 7 с форматом `0.0000`, выполнить patch bold A1:B2, `cell("A1").clear()` либо `range("A1:A1").clear()`, затем `range("A1:A1").set_style(Style(number_format="0.000"))`. A1 пуста и видит `0.000` до сохранения, после повторного to_bytes и открытия General, узел c A1 отсутствует. Оба варианта с commit и без падают из-за очередности удаления и назначения стиля в патчере. Не восстанавливать удалённые значения и ссылки. Проверить также одиночные операции Style после очистки.

Из ревью [50](50-repeating-style-precedence.md). На новой и открытой книге write_column A1:A3 с markers и {{ item.name }} в A2, cell("A2").set_style(Style(number_format="0.00",font=Font(italic=True,name="Arial",size=13))), range("A2:A2").patch_style(Style(font=Font(bold=True))), render двух элементов. В памяти обеих Arial 13 bold italic, после XML/открытия новой Calibri 11 bold без italic, открытой Arial 13 bold italic. Подтверди исправление и для этого теста.

В проверке [41](41-formula-cache-writer.md) на `4847073` подтверждено и для динамического массива. В новой книге вызвать `write('A1', formula=Formula('=SEQUENCE(2)', '001'), style=Style(number_format='0.000'))`. XML содержит `<c r="A1" cm="1" t="str">` без `s`, после чтения General. Обычная Formula с тем же результатом сохраняет `s`. При проверке сохранить метаданные массива, тип и cache.

При диагностике [60](60-protect-table-headers-totals.md) на `dd51496` воспроизведена потеря прямых Style в заголовке и итогах. Новая Workbook, `write_matrix('B2', [['Name', 'Sum'], ['X', 5]], table=TableSpec(name='Items', header_first_row=True, totals={'Sum':'sum'}))`, commit. После `cell('C2').set_style(Style(font=Font(bold=True), number_format='0.0000'))` и `range('B4:C4').set_style(Style(font=Font(bold=True), number_format='0.00%'))` три ячейки оформлены до и после commit. Сохранение и повторное открытие дают всем трём General и bold=False. Проверить обе ветки, не затрагивая формулу итогов и метаданные Table.
