# 40. Сохранить полный прямой Style и оформление пустых ячеек

Type: task
Status: resolved
Blocked by: none

## What to build

Сохранить прямой Style всех поддерживаемых частей, включая ячейки без значения, при создании и редактировании.

## Проблема и воспроизведение

На `9195508` через установленный Python API. `test_worksheet_round_trips_full_direct_style_and_formula_cache` получает Calibri вместо Arial после создания и редактирования. Один `set_style` с форматом `0.00` на незаполненной A1:A1 даёт `<sheetData/>` и `General` после чтения.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить font, fill, border, alignment и number format в XML и при повторном открытии.
- [x] Проверить стилизованный Blank и сохранение Style при замене значения, включая semantic format. Проверка cache выделена в 41.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Проверка из [57](57-range-style-materialization.md) на `2b8bf17`. В открытой книге A1 = 7 с форматом `0.0000`, выполнить patch bold A1:B2, `cell("A1").clear()` либо `range("A1:A1").clear()`, затем `range("A1:A1").set_style(Style(number_format="0.000"))`. A1 пуста и видит `0.000` до сохранения, после повторного to_bytes и открытия General, узел c A1 отсутствует. Оба варианта с commit и без падают из-за очередности удаления и назначения стиля в патчере. Не восстанавливать удалённые значения и ссылки. Проверить также одиночные операции Style после очистки.

Из ревью [50](50-repeating-style-precedence.md). На новой и открытой книге write_column A1:A3 с markers и {{ item.name }} в A2, cell("A2").set_style(Style(number_format="0.00",font=Font(italic=True,name="Arial",size=13))), range("A2:A2").patch_style(Style(font=Font(bold=True))), render двух элементов. В памяти обеих Arial 13 bold italic, после XML/открытия новой Calibri 11 bold без italic, открытой Arial 13 bold italic. Подтверди исправление и для этого теста.

В проверке [41](41-formula-cache-writer.md) на `4847073` подтверждено и для динамического массива. В новой книге вызвать `write('A1', formula=Formula('=SEQUENCE(2)', '001'), style=Style(number_format='0.000'))`. XML содержит `<c r="A1" cm="1" t="str">` без `s`, после чтения General. Обычная Formula с тем же результатом сохраняет `s`. При проверке сохранить метаданные массива, тип и cache.

При диагностике [60](60-protect-table-headers-totals.md) на `dd51496` воспроизведена потеря прямых Style в заголовке и итогах. Новая Workbook, `write_matrix('B2', [['Name', 'Sum'], ['X', 5]], table=TableSpec(name='Items', header_first_row=True, totals={'Sum':'sum'}))`, commit. После `cell('C2').set_style(Style(font=Font(bold=True), number_format='0.0000'))` и `range('B4:C4').set_style(Style(font=Font(bold=True), number_format='0.00%'))` три ячейки оформлены до и после commit. Сохранение и повторное открытие дают всем трём General и bold=False. Проверить обе ветки, не затрагивая формулу итогов и метаданные Table.

## Answer

На `877817f` writer передавал только number format, bold и цвет шрифта, пропускал
координаты без значения и терял оформление при генерации ячеек Table и массива.
Патчер удалял повторно оформленную ячейку после применения Style.

Новая Workbook и best-effort edit используют общую сериализацию частей Style.
Writer создаёт стилизованные Blank и назначает итоговый Style после формирования
ячеек. Патчер сначала удаляет старое содержимое, затем оформляет пустую ячейку.
Исправлены также сброс цветов, отсутствие заливки и кодирование отрицательного
угла поворота в OOXML.

В установленном wheel проверены XML и повторное чтение полного Style при замене
значения, `money` и `percent`, Blank, очистке с последующими Cell и Range Style,
повторном сохранении без старой ссылки, `Template.render` двух строк и
наследовании формата заголовком A2. Сохранены метаданные и cache `"001"` у
`SEQUENCE`, оформление C2 и B4:C4, описание Table и `SUBTOTAL` без cache.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'style or direct_alignment_rotation or template or insert_rows or formula or clear or hyperlink or totals or defaults or empty_sheet or writes_dates' --tb=short` — 315 passed, 220 deselected.
- `cargo test --locked --offline --manifest-path src/adapters/Cargo.toml --lib ooxml::` — 15 passed.
- Прошли `cargo fmt -- --check`, корневой `cargo clippy --locked --offline --all-targets -- -D warnings`, Ruff и `mypy scripts/*.py`.
- Дополнительный Clippy с `--manifest-path src/adapters/Cargo.toml --all-targets -- -D warnings` отклоняет шесть прежних предупреждений в неизменённых строках `ooxml.rs` (`type_complexity`, `useless_conversion`). Desktop Excel не запускался.

### После ревью ef255c0

На `98d52b6` подтверждены и исправлены пять замечаний.

- При повторном использовании парных элементов `color` и `fgColor` в XML
  попадал только открывающий тег. Теперь сериализуется пустой элемент с
  исходными атрибутами. Проверены font, fill без `patternType`, border,
  `theme` и `tint` после `patch_style` и `money=3`.
- Самозакрытая секция `numFmts` раскрывается при добавлении формата.
  Проверены число элементов и ссылка `numFmtId` из `cellXfs`.
- После `clear` патчер берёт Style ID из актуальной модели. Старый атрибут
  `s` больше не возвращается после записи Blank и текста. Проверены также
  запись числа и сохранение Style без очистки.
- `merge` отмечает удаление прежних значений, ссылок и стилей при выполнении.
  Последующий Style внутренней пустой ячейки переживает сохранение,
  повторное открытие и `unmerge`. Запись значения вне anchor запрещена.
- При `write` с `Style` и незаданным `number_format` учитывается формат
  семантического alias. Явный формат и сброс имеют приоритет. Blank не
  применяет формат alias. Сигнатуры не менялись.

На пересобранном wheel `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'style or merge or direct_alignment_rotation or semantic or defaults or clear or template or insert_rows or formula or hyperlink or totals or empty_sheet or writes_dates or add_worksheet' --tb=short` — 357 passed, 218 deselected.
Прошли Rust-тесты `merge_and_clear` в domain (1) и `ooxml::` в adapters (15),
корневые `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings`,
Ruff, `mypy scripts/*.py ruxcel.pyi` и `scripts/check_api_docstrings.py`.
Дополнительные случаи переноса цветов и пропущенных значений остаются в 61 и 62.

### После ревью 73e73b5

На `2a3c4b3` подтверждены и исправлены три замечания.

- При повторной записи `number` с явно заданным Style и `number_format=UNSET`
  применяется `WorkbookDefaults.number`. Проверены предыдущий формат при записи
  без Style, явный формат, сброс через `None` и `Style.default()`.
- Чтение и редактирование используют один XML-парсер для `numFmt`. Новый ID
  выбирается среди свободных начиная с 164. Перенос строки, одинарные кавычки,
  пробелы вокруг `=` и предельный ID 4294967295 не приводят к коллизии.
  За пределами u32 проверен `OSError` при открытии.
- Патчер считает записи в секциях Style по дочерним XML-элементам и обновляет
  `count`. Проверены отсутствующий и устаревший счётчик, пустые секции, XML-
  комментарий и BOM. В двух дополнительных регрессиях для `ns0:styleSheet`
  проверены namespace и счётчики при создании и дополнении `numFmts`.
  Чтение прежних `ns0:xf` остаётся за рамками этой правки.

На пересобранном wheel `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'style or merge or direct_alignment_rotation or semantic or defaults or clear or template or insert_rows or formula or hyperlink or totals or empty_sheet or writes_dates or add_worksheet or number_format' --tb=short` — 383 passed, 216 deselected.
Прошли `cargo test --locked --offline --manifest-path src/adapters/Cargo.toml --lib ooxml::`
(15 тестов), `cargo fmt -- --check`, корневой `cargo clippy --locked --offline --all-targets -- -D warnings`,
Ruff и `mypy scripts/*.py ruxcel.pyi`.
