# Excel Engine

Status: ready-for-agent

## Problem Statement

Пользователю нужна единая Python-библиотека для создания, чтения,
best-effort редактирования и шаблонного заполнения Excel Workbook без выбора
backend-а в публичном API. Библиотека должна одинаково работать с файлами и
bytes, поддерживать табличные данные, стили и контролируемые Excel-шаблоны,
не теряя поддерживаемую модель Workbook при сохранении.

## Solution

Создать Excel Engine с Python API и Rust-core через PyO3. Workbook хранится в
независимом Workbook IR; reader, writer и Template Engine преобразуют эту
модель, не определяя API. Первый релиз включает весь согласованный функционал
создания, чтения, массовой записи, шаблонов, layout и редактирования, а при
работе с существующей книгой сохраняет Pivot tables и sortState.

## User Stories

1. Как Python-разработчик, я хочу создавать Workbook и явный Worksheet, чтобы операции с ячейками не зависели от active sheet.
2. Как Python-разработчик, я хочу открывать XLSX Workbook, чтобы просматривать и изменять существующую таблицу.
3. Как Python-разработчик, я хочу сохранять Workbook в XLSX, чтобы получатель открывал его в Excel.
4. Как Python-разработчик, я хочу открывать Workbook из bytes, чтобы обрабатывать загрузки без временных файлов.
5. Как Python-разработчик, я хочу получать bytes Workbook после сохранения, чтобы вернуть файл из HTTP-обработчика или держать его в памяти.
6. Как автор отчёта, я хочу записывать text, number, money, percent, date, datetime, boolean, formula, link и Excel errors, чтобы значения сохраняли семантику Excel.
7. Как автор отчёта, я хочу передавать один однозначный alias значения в write, чтобы ошибочное содержимое ячейки не записывалось.
8. Как автор отчёта, я хочу defaults для money, date, datetime и percent, чтобы семантические значения форматировались единообразно.
9. Как автор отчёта, я хочу UTC по умолчанию и преобразование aware datetime в timezone Workbook, чтобы экспорт времени был детерминированным.
10. Как автор отчёта, я хочу неизменяемые Style с `UNSET` и частичное применение стиля, чтобы переиспользовать форматирование без побочных эффектов.
11. Как автор отчёта, я хочу настраивать размеры строк и колонок, границы, шрифты, заливки, выравнивание и number format, чтобы отчёт имел нужный вид.
12. Как автор отчёта, я хочу merge и unmerge, чтобы метки и секции отчёта занимали несколько ячеек.
13. Как автор отчёта, я хочу полностью очистить одну ячейку, чтобы удалить её значение, стиль и пересекающийся merge.
14. Как автор отчёта, я хочу полностью очистить Worksheet, чтобы удалить его содержимое, layout, Tables и freeze panes, сохранив имя.
15. Как аналитик, я хочу batch-запись строк, колонок, матриц и заполненных диапазонов, чтобы не вызывать Python для каждой ячейки.
16. Как аналитик, я хочу записывать pandas, Polars и Arrow данные, чтобы табличные данные эффективно сохраняли нативные scalar-типы.
17. Как аналитик, я хочу сортировать DataFrame по имени колонки, а matrix по заголовку или индексу до записи, чтобы вывод имел предсказуемый порядок.
18. Как аналитик, я хочу читать большие листы как поток строк, чтобы read-only обработка не материализовала весь Workbook.
19. Как автор отчёта, я хочу создавать и изменять Excel Table с диапазоном, колонками, стилем, totals row и форматами колонок, чтобы пользователь получил нативную таблицу Excel.
20. Как автор отчёта, я хочу стабильную сортировку Table с null в конце и переносом формул вместе со строками, чтобы результат не удивлял пользователя.
21. Как пользователь, изменяющий Workbook, я хочу сохранять прочитанный sortState, чтобы не терять метаданные сортировки существующей Table.
22. Как пользователь Workbook с Pivot tables, я хочу сохранить их и пометить для refresh, чтобы Excel обновил показываемые данные после изменения.
23. Как автор шаблона, я хочу использовать `{{ root.name }}` и dotted paths в ячейках, чтобы подставлять значения без кода внутри Workbook.
24. Как автор шаблона, я хочу получать typed Excel values в ячейке с единственным placeholder, чтобы даты, числа и boolean оставались пригодными для формул и фильтров.
25. Как автор шаблона, я хочу строковую интерполяцию placeholder внутри текста, чтобы добавлять динамические данные в подписи и описания.
26. Как автор шаблона, я хочу строгий Template context для отсутствующих значений и некорректных repeating rows, но с игнорированием лишних ключей, чтобы ошибки рендера были понятны и не мешали переиспользованию DTO.
27. Как автор шаблона, я хочу повторять строки между `{{#items}}` и `{{/items}}` по элементам коллекции, чтобы корректно расширять списки счетов и отчётов.
28. Как автор шаблона, я хочу значения Formula и Link, чтобы шаблон рендерил нативные формулы и hyperlinks.
29. Как автор шаблона, я хочу выключенный по умолчанию рендер формул и безопасную literal-подстановку при его включении, чтобы обычные context-данные не внедряли фрагменты формул.
30. Как пользователь Workbook, я хочу freeze panes, чтобы сгенерированный лист было удобно использовать в Excel.
31. Как пользователь, открывающий сложный XLSX, я хочу получать предупреждение о неподдерживаемых артефактах по умолчанию, чтобы заметить потенциально lossy best-effort сохранение.
32. Как пользователь известного безопасного XLSX, я хочу отключать предупреждения о неподдерживаемых артефактах через Workbook options, чтобы контролируемый workflow не был шумным.
33. Как пользователь библиотеки, я хочу читать `cell.type`, строковое `cell.value` и типизированное содержимое formula, link, error или date/time по требованию, чтобы не загружать метаданные всех ячеек заранее.
34. Как пользователь библиотеки, я хочу, чтобы сгенерированный Workbook запрашивал пересчёт в Excel, чтобы формулы получили актуальные значения после открытия.

## Согласованные API contracts

Этот раздел нормативен для публичного Python API. Псевдосигнатуры описывают
контракт, а не реализацию bindings. Примеры показывают ожидаемую семантику;
они не добавляют альтернативных API. При расхождении нормативны явные правила
в этом разделе и в `Implementation Decisions` ниже.

### Модель состояний Workbook

У библиотеки три разных режима, которые не следует смешивать:

- `ReadWorkbook` — только чтение существующего XLSX; mutation и save для него
  недоступны.
- `Workbook` — новая или открытая для best-effort редактирования книга. Все
  изменения видны немедленно через логическое состояние `base IR + OperationLog`.
- `Template` — неизменяемый снимок контролируемой книги; единственная операция
  изменения результата — `render`, возвращающая новый независимый `Workbook`.

`commit()` materialize накопленные операции в IR, но не создаёт файл. `save()`
и `to_bytes()` сериализуют неизменяемый snapshot логического состояния и не
меняют исходный Workbook: два последовательных сохранения без новых операций
семантически эквивалентны. Path-based save пишет временный файл рядом с целью и
заменяет цель только после успешной записи; `to_bytes()` временный файл не
использует.

### Workbook и ячейки

```python
wb = Workbook.new(
    defaults=WorkbookDefaults(timezone="UTC"),
    named_styles={"header": Style(font=Font(bold=True))},
)
ws = wb.add_worksheet("Report")

read_only = Workbook.open_read("source.xlsx")
loaded = Workbook.open_edit("source.xlsx")
loaded_from_bytes = Workbook.open_edit_bytes(data)
template = Workbook.open_template("invoice.xlsx")
result: bytes = loaded.to_bytes()

cell = ws.cell("A1")
raw: str = cell.value
kind: CellType = cell.type
```

Например, запись не требует `save()`, чтобы стать наблюдаемой:

```python
ws.write("A1", number=10)
assert ws.cell("A1").value == "10"
assert ws.cell("A1").number == 10

wb.commit()                 # переносит операции в IR
assert wb.to_bytes()        # сериализует тот же наблюдаемый результат
```

`cell.value` всегда строковый: blank — `""`, formula — expression, link — URL
назначения. `cell.type` имеет одно из значений `EMPTY`, `TEXT`, `NUMBER`,
`BOOLEAN`, `DATE`, `DATETIME`, `FORMULA`, `LINK`, `ERROR`. После проверки type
доступны `number`, `boolean`, `date`, `datetime`, `formula`, `link` и `error`;
несовпадающий accessor, в том числе `cell.link` не у LINK, даёт TypeError.
`date` и `datetime` возвращают Python `date` и `datetime`. `cell.clear()`
удаляет value, style и пересекающийся merge.

```python
ws.write("A1", number=10)
ws.write("A2", date=date(2026, 9, 6))
ws.write("A3", formula="=SUM(A1:A2)")
ws.write("A4", link="https://example.com")
ws.write("A5", blank=True)
ws.write("A6", error=ExcelError.NA)
wb.commit()
ws.insert_rows(row=5, count=1, format_from="above")
```

`write` принимает ровно один semantic alias, включая `blank=True`. `Link` может
не иметь display text: строковый URL — его сокращённая форма и отображается как
URL. `None`, pandas `NA` и `NaT` записывают blank без удаления style; `clear()`
дополнительно удаляет style.

`Formula(expression, cached_value=None)` принимает кеш из `str`, `int`,
`float`, `bool` или `ExcelError`. `None` означает отсутствие кеша, пустая
строка задаёт текстовый кеш. В отличие от записи числа в ячейку,
`Decimal` для кеша не принимается. Неподходящий тип даёт `TypeError`,
недопустимое число — `ValueError`. См. [решение Q2](issues/47-public-api-decisions.md#q2--formula-link-и-template-options)
и [B103](../bug-fixes/issues/103-formula-cache-types.md).

Для новой внутренней ссылки ограничение 2 080 символов включает начальный
знак `#`. При сохранении соседней ячейки существующие адреса не изменяются
([70](../bug-fixes/issues/70-internal-link-writer.md)).

Для внешней ссылки пустой адрес, адрес из одних пробелов или недопустимый
в XML символ дают `ValueError` при записи. Если writer новой книги при
разборе файлового адреса оставил пустой `Target`, `save` и `to_bytes`
завершаются `OSError`. В исходной книге `r:id` гиперссылки должен
соответствовать ровно одной связи типа `hyperlink` с непустой целью.
Несколько ячеек могут использовать одну связь. Для внутренних ссылок
без `r:id` сохраняется `location`. См. [B95](../bug-fixes/issues/95-external-link-xml.md),
[B96](../bug-fixes/issues/96-internal-link-origin.md) и
[B100](../bug-fixes/issues/100-hyperlink-relationship-target.md).

Внешние адреса с готовыми последовательностями `%HH` сохраняются без
повторного кодирования знака процента. `%2F` и `%252F` остаются
разными адресами. Передавайте корректно закодированный URL. Если
смешивать пробелы и готовые коды, их обработка может различаться
между writer и патчером. См. [B104](../bug-fixes/issues/104-external-link-encoded-target.md).

Вызов `freeze_panes(0, 0)` снимает закрепление. Для прокрутки должна оставаться
хотя бы одна строка и одна колонка. См. [48](../bug-fixes/issues/48-edited-freeze-panes.md).

`write` без `style` сохраняет текущий direct style ячейки. При `style=...`
указанный Style полностью заменяет direct style. Приоритет number format при
записи: `style.number_format`, затем format semantic alias, затем существующий
format ячейки. Поэтому `money=10` намеренно заменяет прежний date format
стандартным money format, а `number=10` оставляет существующий format, если
явный Style и semantic format не переданы.

При записи даты и времени через matrix, row, column, заполнение Range и
DataFrame применяются форматы книги для date и datetime. Явный формат
столбца при записи Table имеет приоритет. При подстановке в целую ячейку
шаблона сохраняется заданный в шаблоне числовой формат. При компиляции учитываются
явный General и сброс кода через Style. Формат Table действует для
оформленных ячеек тела. После очистки ячейки или снятия формата
столбца для даты без прямого формата используются настройки Workbook.
При `Template.compile` одно изменение шрифта после очистки не восстанавливает
формат столбца. Если сначала сохранить шаблон, XLSX не содержит историю
очистки, и для оформленной ячейки с нулевым кодом в столбце General
действует явный формат столбца.
При снятии формата столбца сохраняется явная правка стиля ячейки.
После сохранения одинаковые коды ячейки и столбца могут быть неразличимы.

В исходном XLSX сохраняется ненулевой идентификатор нераспознанного
формата. Нулевой идентификатор без других признаков не позволяет
отличить явный General от неявного. В этом случае при подстановке даты
используется формат книги. Чтение DATE и DATETIME из XLSX зависит от
распознаваемого кода формата
([86](../bug-fixes/issues/86-batch-date-formats.md)).

| Вход | Результат | Style |
|---|---|---|
| `text=""` | текстовая пустая строка | сохраняется |
| `blank=True`, `None`, `NA`, `NaT` | blank | сохраняется |
| `cell.clear()` | blank | удаляется вместе с merge, если он пересекается |
| `formula=...`, `Link`, `ExcelError` | нативный Excel-объект | сохраняется, если явно не заменён |

`cell.style` возвращает отсоединённый неизменяемый полный прямой Style без
`UNSET`, включая Excel defaults, и никогда не возвращает `None` или внутренний
StyleId. Он не вычисляет визуальный эффект Table и conditional formatting.
Правила conditional formatting открытого XLSX сохраняются без изменений, но не
имеют API чтения, создания или изменения в v1.
`Style` с `UNSET` — разреженное описание: `patch_style(style)` меняет только
заданные поля, а `None` явно сбрасывает поле к Excel default. Это правило
рекурсивно для вложенных частей: `Style(font=UNSET)` не меняет шрифт,
`Style(font=None)` сбрасывает весь шрифт, а `Style(font=Font(bold=True))`
меняет только `bold`; `Font(color=None)` сбрасывает только цвет.
`cell.set_style(style)` и `range.set_style(style)` полностью заменяют стиль:
`UNSET` в них означает Excel default. `Style.default()` — явный полный сброс к
Excel default. Пустой `Style()` — no-op только для `patch_style`; отдельного
полного no-op style и `clear_style()` нет. `write(..., style=style)` применяет
Style как полную замену к записываемой ячейке. Cell предоставляет `style`,
`set_style`, `patch_style` и
`set_named_style`; Range — только три mutating-метода без `range.style`, потому
что стили ячеек диапазона могут различаться.

В v1 `Style` содержит `font`, `fill`, `border`, `alignment` и
`number_format`. `Font` поддерживает имя, размер, bold, italic, underline,
strike и `Color`; `Fill` — solid и `Color`; `Border` —
left/right/top/bottom/diagonal, где у каждой стороны есть style и `Color`;
`Alignment` — horizontal/vertical, wrap, shrink, indent и rotation.
`Color.hex("#RRGGBB")`, `Color.rgb(r, g, b)` и `Color.rgba(r, g, b, a)`
создают неизменяемый value object с нормализованным `#RRGGBB`. Каналы RGB —
целые `0..255`; alpha равен `255` либо `1.0`, иначе `ValueError`: прозрачность
не имеет сохраняемой визуальной семантики в Excel cell style. Theme, indexed
и tint colors, а также `quotePrefix`, `pivotButton` и другие не редактируемые
поля стиля сохраняются из открытого XLSX, пока не заменяется соответствующее
поле, но не входят в публичный API v1.
Theme/indexed/tint color при чтении нормализуется в RGB; `patch_style`, не
меняющий color, сохраняет исходную форму, а `set_style(cell.style)` или
применение этого Style к другой ячейке материализует цвет как RGB. `protection`
в v1 исключён. Style color принимает только `Color`, а `number_format` — любую
непустую строку Excel без разбора библиотекой. Все Style constructors
keyword-only; их поля по умолчанию имеют `UNSET`, а `None` сбрасывает поле при
patch. `Font.name` — непустая строка, `Font.size` — конечное число больше нуля,
`underline` — `single`, `double`, `singleAccounting` или `doubleAccounting`;
`Fill.pattern` — только `solid`; `BorderSide.style` — одно из значений OOXML
border style; `Alignment.horizontal` и `vertical` — соответствующие OOXML
alignment values, `indent` — неотрицательное целое, `rotation` — `-90..90`
либо `255`. Недопустимые значения перечислимых свойств Style завершаются
`ValueError` до изменения Workbook.

Style-операции применяются в порядке Python-вызовов. `set_style` и
`set_named_style` полностью заменяют direct style в пересекающихся ячейках,
`patch_style` меняет только заданные поля, `write()` без `style` сохраняет
текущий стиль, а с `style` заменяет его; `clear()` удаляет value и direct style.

Чтобы получить производный стиль для переиспользования, `Style.apply(patch)`
возвращает новый Style, не меняя исходный, по тем же рекурсивным правилам, что
и `patch_style`:

```python
base = ws.cell("A1").style
emphasis = base.apply(Style(font=Font(bold=True)))
ws.range("A2:A100").set_style(emphasis)
```

```python
wb = Workbook.open_edit(
    "report.xlsx",
    named_styles={
        "header": Style(font=Font(bold=True), fill=Fill(color=Color.hex("#1F4E78"))),
        "currency": Style(number_format="#,##0.00 ₽"),
    },
)
ws = wb.worksheet("Report")
ws.range("A1:F1").set_named_style("header")
```

`named_styles` передаётся в `Workbook.new`, `Workbook.open_edit` или
`Workbook.open_edit_bytes` и задаёт library-only неизменяемый registry уровня
редактируемого Workbook. `set_named_style` сразу разрешает имя в Style и
применяет его как обычный полный Style; имя не сериализуется в XLSX, а ячейка
не хранит обратную связь с registry. Открытая книга не импортирует Excel named
styles в registry. У `ReadWorkbook` и `Template` registry нет. Неизвестное имя
или отсутствие registry завершается `KeyError` до изменения Workbook.

`Workbook.open_read` и `Workbook.open_read_bytes` возвращают `ReadWorkbook`,
который не поддерживает mutation и save. `Workbook.open_edit` и
`Workbook.open_edit_bytes` возвращают редактируемый Workbook.
`Workbook.open_template` и `Workbook.open_template_bytes` возвращают Template,
доступный только для render;
`Template.compile(workbook)` остаётся способом скомпилировать контролируемую
книгу в Template.

### Range и массовая запись

```python
items = ws.range("A1:C10")
items.clear()
items.merge()
items.set_style(header_style)
items.patch_style(Style(font=Font(bold=True)))
items.set_named_style("header")

ws.write_row("A1", ["Product", "Qty"])
ws.write_column("A2", ["Laptop", "Mouse"])
ws.write_matrix("B2", [[2, 900], [5, 20]])
ws.fill_range("D2:D100", value=0)
```

Range применяет операцию ко всему прямоугольному диапазону. `write_matrix`,
`write_dataframe` и `fill_range` фиксируют вход при вызове и создают одну
batch-операцию без отдельных вызовов Python API для каждой ячейки.
При заполнении через `fill_range` и `Range.fill` каждая ячейка
получает то же выражение Formula и тот же необязательный cache. Ссылки не
сдвигаются. Пустая строка отличается от отсутствующего cache
([75](../bug-fixes/issues/75-fill-formula-cache.md)).

Крайние фигурные скобки в выражениях и подстановках шаблонов сохраняются,
в том числе без начального `=`. Прежняя обработка формы `{=…}` при записи
новой книги сохраняется. Публичный API не создаёт группы формул массива
([81](../bug-fixes/issues/81-formula-trailing-brace.md)).

При создании или изменении Formula предел составляет 8 192 символа Unicode.
Начальный маркер `=` не входит в подсчёт. Для новой книги учитываются и
префиксы функций, которые writer добавляет в XLSX. Подстановка в шаблон,
сдвиг ссылок или создание итога Table могут увеличить выражение. Проверяется
конечная длина до изменения книги. Длинные выражения из исходной книги при
несвязанных правках остаются нетронутыми ([79](../bug-fixes/issues/79-formula-length-before-mutation.md)).

Операции применяются в порядке Python-вызовов. Ленивая batch-операция всегда
владеет snapshot входных данных: последующее изменение списка, DataFrame или
буфера вызывающим кодом не меняет результат. Операции, меняющие координаты
существующих данных (`insert_rows` и сортировка), требуют предварительного
`commit()`.

`Range.clear()`, пересекающий Table, очищает только её body и не меняет границы.
Пересечение header row, totals row или границы Table завершается `ValueError`;
для удаления Table вместе с данными и форматированием используется
`ExcelTable.delete()`. `merge()` допустим только вне Table и для
непересекающегося диапазона: он сохраняет anchor, удаляет values и styles
остальных ячеек, а `unmerge()` не восстанавливает удалённое. Запись в
неякорную ячейку merge завершается `ValueError`.

При объединении, сортировке и удалении Table защита групп Formula
действует и без предварительного чтения `Cell.formula`. При удалении
части shared-группы уцелевшие формулы получают самостоятельные выражения
с учётом относительных адресов. Удаление anchor spill очищает результаты
без потери прямого стиля за пределами операции. См. [B90](../bug-fixes/issues/90-merge-formula-groups.md)
и [B94](../bug-fixes/issues/94-table-formula-groups.md).

### Excel Table

```python
spec = TableSpec(
    headers=["Item", "Amount"],
    name="Sales",
    sort_by=[SortKey("Amount", descending=True)],
)
table = ws.write_matrix("A2", rows, table=spec)

current = table.spec              # отсоединённый изменяемый snapshot
current.totals = {"Amount": "sum"}
wb.commit()                       # current сохраняет sort_by
table.apply_spec(current)         # атомарная валидация и применение

same = ws.table("Sales")
top_left = same.top_left
same.delete()
```

Table создаётся через `write_dataframe(..., table=...)`,
`write_matrix(..., table=...)` или `add_table(range, spec)`. `headers` и
`header_first_row=True` взаимоисключающие. `totals=None` удаляет totals row,
пустой mapping даёт ValueError. Изменение Table выполняется только через
`apply_spec`; отдельного `convert_to_range` нет.

Формат Table без строк данных пока требует решения владельца
([Q3](../bug-fixes/issues/53-table-without-body.md#q3-excel-table-без-строк-данных)).
Нужно согласовать создание и сужение диапазона до одного заголовка,
в том числе с totals. Это не меняет согласованное правило записи
заголовков пустого DataFrame с колонками без Table.

`column_formats` — mapping имени header в непустую Excel format string.
`totals` принимает только `sum`, `average`, `count`, `min` и `max`; labels и
custom formulas в v1 не поддерживаются. `style` может быть только встроенным
именем Excel: `TableStyleLight1`…`TableStyleLight21`,
`TableStyleMedium1`…`TableStyleMedium28` или `TableStyleDark1`…`TableStyleDark11`.

`TableSpec.sort_by` — единственный параметр сортировки: строки тела
переставляются стабильно до создания Table, header и totals row не сортируются.
`SortKey` принимает имя header либо 1-based индекс колонки Table; отдельной
сортировки у `write_matrix` и `write_dataframe` нет.
Ключ допускает только однородные TEXT, NUMBER, DATE, DATETIME или BOOLEAN;
blank всегда идёт в конце независимо от направления. Formula, Error, Link и
смешанные типы ключа дают `ValueError`. При сортировке перемещается ячейка
целиком, включая formula, style и Link relationship.

При редактировании XLSX исходная дата в ячейке с `t="d"` может не иметь
представления в Workbook. Непустую дату нельзя затереть при переносе
заголовка или добавлении итогов. Сортировка тела с такой датой даёт
`ValueError` до изменения строк, даже если ключ находится в другом столбце.
После явной очистки или замены учитывается текущее содержимое ячейки.
Пустая ячейка со стилем сама по себе операции не мешает. При переименовании
таблицы или заголовка дата под прежней функцией итогов сохраняется. См.
[B105](../bug-fixes/issues/105-table-source-xml-values.md).

Если гиперссылка охватывает несколько ячеек, запрет сортировки по Link
относится к каждой из них. Участки вне таблицы остаются на месте
([B93](../bug-fixes/issues/93-table-grouped-hyperlinks.md)).

`ExcelTable.spec` возвращает отсоединённый изменяемый snapshot, поэтому
изменение объекта само по себе не затрагивает книгу. Только `apply_spec()`
атомарно валидирует и применяет его. Изменение range не перемещает ячейки;
пересечение с другой Table, merge или занятой totals row запрещено.

При создании и переименовании Table допускаются до 255 ASCII-букв, цифр и
знаков подчёркивания. Первая позиция — буква или знак подчёркивания.
Имя уникально для всей книги без учёта регистра и не должно совпадать
с адресом A1 в пределах сетки листа. Правило не переименовывает Table
в исходных файлах. Имена `RC`, `R2C` и `R2C1` остаются допустимыми.
Когда имя не задано, при создании выбирается свободное имя вида `TableN`,
а при `apply_spec` сохраняется текущее ([80](../bug-fixes/issues/80-table-name-validation.md)).

Прямая запись значений в строку заголовков или итогов отклоняется целиком
с `ValueError`. Изменять значения в теле и оформление любой строки можно.
При переносе заголовка разрешены пустая ячейка, совпадающий текст или
освобождаемый итог этой же таблицы. Изменение собственных заголовков
допустимо через `apply_spec`. Если в исходной книге у таблицы нет строки
заголовков (`headerRowCount="0"`), первая строка относится к данным.
См. [60](../bug-fixes/issues/60-protect-table-headers-totals.md).

Перед `add_table` со вставкой явных заголовков или сортировкой существующих
строк требуется завершить отложенные записи через `commit()`. То же правило
действует для `apply_spec` с непустым `sort_by`, даже если ключи сортировки
остались прежними. Учитываются и записи на других листах.
Создание таблицы над готовым диапазоном без сдвига и сортировки не требует
`commit()` ([52](../bug-fixes/issues/52-add-table-commit.md)).

`column_formats` относится к спецификации столбцов и применяется к телу.
Изменение прямого стиля или очистка отдельной ячейки не меняет этот
параметр. Старый файл без метаданных формата столбца сохраняет прямые
стили ячеек. Если формат столбца заменили, затем сняли, исходный
прямой формат открытой книги может восстановиться. Для новой ячейки
без собственного оформления остаётся `General`. См. [64](../bug-fixes/issues/64-preserve-table-column-formats.md).

Если Table служит Pivot source, запись значений в её body разрешена. `apply_spec()`
допускает только изменения, которые не меняют schema: style и totals без
изменения колонок и range. Переименование разрешено и обновляет зависимые Pivot caches.
Изменение range, headers или column formats, добавление/удаление столбцов и
удаление такой Table завершаются `ValueError` до изменения.

### Редактирование исходных листов и связей

Выходной лист сводной таблицы определяется по внутренней связи
`pivotTable`, в том числе при отсутствии `pivotTableParts`. При очистке
выходного листа общий кэш и его записи сохраняются до очистки последнего
потребителя. Связи с неподходящей целью не должны оставлять в сохранённой
книге ссылки на удалённые части ([82](../bug-fixes/issues/82-pivot-output-relationships.md)).

Обычный диапазон источника Pivot нельзя перемещать вставкой или повтором
строк. Допустимое смещение области вывода меняет её координаты и в книге,
и в `location` исходной части Pivot. См. [B98](../bug-fixes/issues/98-pivot-structural-ranges.md).

При изменении ячеек в открытой книге имеющийся элемент `dimension`
отражает границы записанных ячеек, включая пустые с прямым стилем.
Это относится к вставке, повторам шаблона и итогам Table. При отсутствии
элемента он не добавляется. В пустом листе имеющийся диапазон становится
`A1`. Для ячеек и строк учитывается пространство имён самого листа
([87](../bug-fixes/issues/87-edited-sheet-dimension.md)).

Пустая ячейка вида `<c s="2"/>` без адреса занимает первую колонку
в начале строки либо следующую после предыдущей ячейки. При правке
соседних данных её координата сохраняется. При выходе за границы
листа обычное открытие отклоняет файл. Ячейкам со значением или
формулой по-прежнему нужен явный адрес
([88](../bug-fixes/issues/88-implicit-blank-style.md)).

В атрибутах связей числовые ссылки XML внутри URI пространства имён
равнозначны самим символам ([83](../bug-fixes/issues/83-relationship-attribute-namespace.md)).

### Template

```python
template = Template.compile(workbook)
rendered = template.render({
    "customer": {"name": "Ada"},
    "items": [{"name": "Service", "amount": 100}],
    "total": 100,
})
```

Подстановки используют `{{ root.customer.name }}`. Repeating rows задаются
отдельными строками `{{#items}}` / `{{/items}}`; внутри используются
`{{ item.name }}`, а доступ к общему context — только через `root`. Template
не вычисляет агрегаты. Формулы в или вокруг повторяемых строк запрещены;
рендер formula placeholders выключен по умолчанию.

Marker занимает отдельную непустую строку и удаляется при render. Вложенные,
пересекающиеся и непарные blocks завершаются `ValueError`; пустая коллекция
удаляет block целиком. Повторяются строки либо соседние группы строк, но не
произвольные прямоугольные регионы. Отсутствующий path — ошибка, а явный
`None` остаётся существующим значением; лишние ключи context игнорируются.

Контекст `Template.render` и вложенные пути принимают `Mapping`, в том
числе `UserDict` и `MappingProxyType`. Для единственной подстановки
`Formula` выражение и кеш берутся из одного объекта. Если поле
отсутствует, в ошибке указан адрес исходной ячейки или диапазон строк
повторяемого блока. Конструктор и свойства `TableSpec` и параметр
`named_styles` также принимают `Mapping` и копируют его содержимое.
Список пар вместо `Mapping` даёт `TypeError`. См. [B102](../bug-fixes/issues/102-python-mapping-inputs.md).

Ячейка, состоящая ровно из одного placeholder, получает typed Excel value.
В текстовой интерполяции `None` становится пустой строкой, `bool` — `TRUE` или
`FALSE`, а `date` и `datetime` — ISO-8601 строкой. Литералы `{{` и `}}`
записываются как `{{{{` и `}}}}`. Malformed placeholder даёт `ValueError`.

Повторяемый блок не может пересекать merge или Excel Table. Link разрешён:
при повторе копируются и display value, и relationship. Формулы внутри, ниже
или ссылающиеся на строки block запрещены. При включённом formula render
placeholder разрешён только вне Excel string literal; scalar превращается в
безопасный Excel literal, а raw formula принимает только `Formula`.

Подстановка в заголовок или итог Table запрещена так же, как прямая
запись в защищённую строку. Подстановка в тело разрешена
([B92](../bug-fixes/issues/92-template-table-protected-rows.md)). При смещении таблицы
вместе с ней смещаются существующий фильтр и диапазоны условий сортировки
([B91](../bug-fixes/issues/91-template-table-range.md), [B99](../bug-fixes/issues/99-table-sort-state-shift.md)).
Изменение только границы Table через `apply_spec` не перемещает ячейки
и само по себе не сдвигает адреса сортировки.
Для проверки пересечений Formula учитывается весь диапазон группы,
включая пустые позиции ([B97](../bug-fixes/issues/97-template-formula-groups.md)).

### Streaming row batches

```python
import ruxcel as xl

config = BatchConfig(
    start_row=2,
    start_column="A",
    end_column="F",
    batch_size=1_000,
    metadata=False,
)

with xl.scan_batches("report.xlsx", sheet="Data", config=config) as batches:
    for batch in batches:
        assert isinstance(batch, RowBatch)
        for row in batch.rows:
            for cell in row:
                process(cell.value, cell.type)
```

`start_row` 1-based; `end_column` обязателен; `batch_size` положителен. Каждый
`RowBatch(start_row, rows)` прямоугольный и содержит неизменяемые `BatchCell`.
Они поддерживают read-интерфейс Cell, но не mutation. Blank gaps сохраняются,
trailing blank rows не выдаются. `end_column` ограничивает выдачу и
materialization, но не последовательное прохождение XML правее этой колонки.
Без `metadata=True` hyperlinks представлены TEXT; с ним они представлены LINK,
а `BatchCell.value` возвращает URL. Formula в BatchCell содержит только
expression и optional cached value, без formula-group metadata.

Streaming reader — context manager: библиотека закрывает источник по path,
bytes остаются во владении вызывающего кода. Ошибка повреждённого XLSX, найденная
после выдачи нескольких batch, возникает на следующей итерации; уже выданные
batch не отзываются. Поток не строит Workbook IR и materialize только ячейки
выбранного прямоугольника, хотя XML правее `end_column` последовательно
пропускается. После `close()` или выхода из контекста итератор исчерпан.
Повторный `close()` допустим. Уже выданные строки сохраняются
([74](../bug-fixes/issues/74-closed-batch-scanner.md)).

При открытии Workbook для чтения, редактирования и шаблонов ограничения
одинаковы для пути и байтов. Суммарный размер распакованных частей, степень
сжатия отдельной части и глубина XML проверяются до построения Workbook.
Точное равенство пределу разрешено. Глубина включает корневой и пустые
элементы ([73](../bug-fixes/issues/73-workbook-open-load-limits.md)).
При открытии Workbook с неподдерживаемыми объектами через read, edit
или template выдаётся одно предупреждение с именем вызванного метода,
если предупреждения включены ([78](../bug-fixes/issues/78-workbook-open-warnings.md)).
Внешние подключения распознаются по внутренней связи книги с частью
`connections`. При этом Ruxcel не обращается к источнику данных
([85](../bug-fixes/issues/85-external-connections-warning.md)).
Сигнатура и момент проверки для `scan_batches` остаются предметом
[решения 48](issues/48-streaming-load-contract.md).

### DataFrame adapters

`pandas`, `polars` и `pyarrow` не входят в базовую установку. Соответствующие
extras: `ruxcel[pandas]`, `ruxcel[polars]`, `ruxcel[arrow]`. Вызов adapter API
без нужного extra завершается ImportError с инструкцией установки. pandas и
Polars проходят через Arrow; индекс DataFrame и Polars row index не записываются.

`write_dataframe` проверяет значения, которые передаёт pandas. Числовой
`NaN` вызывает `ValueError`. Например, pandas может преобразовать `[1, None]`
в столбец `float64` с `NaN` ещё до вызова. Если в столбце сохранились
`None`, `pd.NA` или `pd.NaT`, они записываются как Blank. Для чисел с
пропусками подходит `pd.Series([1, pd.NA], dtype="Float64")`.

Для десятичных чисел Arrow поддерживаются схемы `Decimal128` и `Decimal256`
с общим ограничением в 15 значащих цифр. В столбцах `Decimal32` и `Decimal64`
любое значение, отличное от `null`, включая число 0, вызывает `ValueError`.
При записи без Excel Table столбец без строк даёт только заголовок,
а столбец из одних `null` — заголовок и пустые ячейки.

MultiIndex, nested Arrow types, object/string/datetime64 buffers, non-contiguous
или big-endian NumPy/memoryview buffers завершаются `ValueError`. Поддерживается
только двумерный C-contiguous native-endian buffer с primitive bool, signed /
unsigned integer, float32 или float64 dtype. Empty DataFrame с колонками пишет
headers; DataFrame без колонок завершается `ValueError`. Duplicate headers
допустимы вне Table, но запрещены для Table.

Для `memoryview` поддерживаются явный нативный порядок байтов и целые
форматы `n` и `N`. Для непустых буферов границы листа проверяются
по форме и стартовой ячейке до распаковки. При нулевой высоте запись
пропускается, при нулевой ширине учитывается высота. Для создания Table
нужны непустые данные. См. [B101](../bug-fixes/issues/101-native-memoryview-formats.md).

Timestamp из DataFrame обозначает момент времени. Если часовой пояс
не задан, исходное время считается UTC. Как и для одиночной записи,
в XLSX попадает местное время в часовом поясе Workbook без смещения.
За пределами годов 1–9999 до преобразования, в UTC или после перевода
в пояс книги операция завершается с `ValueError` до изменения листа.
Это правило не сдвигает календарные даты без времени
([84](../bug-fixes/issues/84-dataframe-timestamp-timezone.md)).

## Текущий статус решений

Согласованные выше contracts и Implementation Decisions остаются целевым
scope. Исторические FN закрывали решения, а не доказывали реализацию.
Актуальный порядок приёмки описан в [сводке](../release-readiness.md)
и [карте](map.md). Сигнатура и момент проверки лимитов потока вынесены
в [48](issues/48-streaming-load-contract.md). Вопрос о позиционных аргументах
конструктора `LoadLimits` разобран в [49, Q5](issues/49-enforce-streaming-limits.md#q5-позиционные-аргументы-loadlimits).
До ответа действует текущий API. Для совместимости с типизаторами используйте
именованные аргументы конструктора.

Недостающие публичные сигнатуры согласованы в
[47 — публичный API](issues/47-public-api-decisions.md). Release gate и
матрица сред согласованы в [44](issues/44-production-release-gate.md) и
[45](issues/45-release-support-matrix.md); copyright MIT указан в
[tech-debt/04](../tech-debt/issues/04-add-mit-license.md#comments).

## Implementation Decisions

- Публичный API предоставляет явные Workbook и Worksheet; у Workbook нет active sheet.
- Python-вызовы проходят через Rust-core с PyO3. Независимый от backend-а Workbook IR содержит worksheets, cells, scalar values, Formula, styles, dimensions, merges, Tables и отложенные WriteBlock-данные.
- calamine читает значения, базовую структуру и формулы листов без shared Formula. OOXML reader поставляет поддерживаемые styles, layout, Tables, sortState и Pivot table metadata. rust_xlsxwriter записывает новые XLSX Workbook, а OOXML Patcher сохраняет изменения открытого Workbook.
- Открытые Workbook редактируются в best-effort режиме. Неподдерживаемые charts, slicers, ActiveX controls, external connections и drawings предупреждают при открытии по умолчанию. `OpenOptions(warn_on_unsupported_artifacts=False)` отключает предупреждение.
- `Workbook.open_read_bytes`, `Workbook.open_edit_bytes`, `Workbook.open_template_bytes` и `Workbook.to_bytes()` имеют ту же семантику, что и соответствующий path-based I/O.
- `WorkbookDefaults` содержит семантические defaults. UTC — timezone по умолчанию; naive datetime считается UTC, а aware datetime нормализуется в timezone Workbook до записи timezone-free значения Excel.
- `write` принимает ровно один alias; отсутствие alias или конфликтующие aliases завершаются TypeError. Явный number format имеет приоритет над форматом alias.
- Styles — неизменяемые value objects, интернируемые по содержимому. `cell.style` возвращает прямой стиль, не вычисляя Table или conditional formatting. `Style` включает font, fill, border, alignment и number format, но не protection; его colors — публичные `Color`, создаваемые через `Color.hex`, `Color.rgb` либо `Color.rgba` с непрозрачным alpha. `number_format` принимает любую непустую Excel format string без разбора библиотекой; недопустимые значения перечислимых свойств завершаются ValueError до изменения. Theme/indexed/tint color нормализуются в RGB при чтении и сохраняют исходное представление только при patch без изменения color; при set_style или повторном применении Style становятся RGB. Другие не редактируемые поля, включая styles строк и колонок, а также conditional formatting, сохраняются при round-trip открытого XLSX, пока не изменяется соответствующий объект, но не имеют публичного API. `Style` и его вложенные value objects различают отсутствие изменения, reset и замену: `UNSET` не меняет поле при `patch_style`, `None` сбрасывает его к Excel default, а заданный value object рекурсивно меняет только заданные поля. При полной замене через `set_style` или `write(..., style=...)` `UNSET` означает Excel default. Приоритет number format: `style.number_format`, затем format семантического alias, затем существующий format ячейки. Named styles — library-only неизменяемый registry редактируемого Workbook, передаваемый при `new` или `open_edit`: имя разрешается в Style при применении полной заменой и не становится Excel Cell Style; у ReadWorkbook и Template registry нет.
- Workbook хранит `base IR + OperationLog`: успешная операция валидируется и сразу видна через логическое наложение журнала, но может быть отложенно materialized и оптимизирована. `Workbook.commit()` атомарно materialize все накопленные операции в base IR и очищает журнал, не создавая XLSX. Входы batch-операций фиксируются snapshot при вызове. `Range.set_style` и `Range.patch_style` хранятся последовательностью ленивых прямоугольных style-blocks, сохраняя порядок вызовов, и не materialize отдельные ячейки до чтения конкретной ячейки, `commit()` или сериализации. При materialization они сворачиваются в итоговые области; XLSX получает стили отдельных ячеек, поскольку не поддерживает произвольный Range style. Оптимизация — внутренняя деталь без публичного `optimize()`: она сохраняет наблюдаемый порядок, интернирует одинаковые styles, безопасно объединяет последовательные изменения одного свойства и оставляет финальные dimensions. В частности, совместимые `write()` и последующий `set_named_style()` для тех же ячеек сворачиваются в итоговое изменение при materialize/serializing, не меняя того, что видят reads между вызовами. `merge → unmerge`, template regions и metadata не оптимизируются. `save()` сериализует неизменяемый snapshot логического состояния и не меняет Workbook: повторный save без изменений семантически эквивалентен первому. Path-based save пишет временный файл рядом с целью и заменяет её только после успеха; `to_bytes()` не использует временных файлов.
- `Worksheet.cell(address).clear()` удаляет стиль и содержимое ячейки и отменяет пересекающийся merge. `Worksheet.clear()` также удаляет merges, Tables, freeze panes и dimensions строк/колонок; имя Worksheet сохраняется. Если на листе расположен Pivot table, `Worksheet.clear()` удаляет Pivot tables этого листа и их неиспользуемые caches; если очищаемая Table служит источником Pivot на другом листе, операция завершается ValueError.
- `merge` следует Excel: допустим только для непересекающегося range вне Table, сохраняет anchor и удаляет values и styles остальных ячеек; `unmerge` сохраняет anchor без восстановления удалённого. Запись в неякорную ячейку merge завершается ValueError. Для `clear` сохраняется отдельное удобное правило: очистка ячейки сначала отменяет пересекающийся merge.
- `Worksheet.insert_rows(row, count=1, format_from="above")` вставляет `count` целых строк перед `row` и требует предварительного `Workbook.commit()`. Он обновляет A1-ссылки и диапазоны во всех formulas, включая absolute/mixed references и quoted sheet names. Structured references остаются без изменения. Внешние workbook-ссылки, 3D references и другая нераспознанная конструкция formula завершаются ValueError до изменений. Новые строки получают style и высоту строки сверху; `format_from="below"` выбирает строку снизу. Значения новых строк остаются blank. Вставка, пересекающая Excel Table или область вывода Pivot table, завершается ValueError; отдельного `ExcelTable.insert_rows` нет.
- Семантика `insert_rows` для merge ranges, hyperlinks и freeze panes определяется Excel fixture, созданным в desktop Excel; fixture является нормативным контрактом и проверяется в regression suite.
- write_row, write_column, write_matrix, write_dataframe и fill_range создают batch-операции. Matrix должна быть прямоугольной и укладываться в лимиты Worksheet. Операции, меняющие координаты уже записанных данных, требуют предварительного `Workbook.commit()`; это относится к `insert_rows` и сортировке. При commit целый пересекающийся WriteBlock materialize, но частичная materialization не является гарантией API.
- `TableSpec.sort_by` — единственная настройка сортировки. `SortKey` принимает
  имя header либо 1-based индекс колонки Table; `write_matrix` и
  `write_dataframe` не принимают отдельную настройку сортировки.
- pandas, Polars и pyarrow — optional extras: `ruxcel[pandas]`, `ruxcel[polars]` и `ruxcel[arrow]`. Соответствующий вызов без установленного extra завершается ImportError с точной подсказкой установки. pandas и Polars преобразуются через Arrow; Arrow-данные пересекают границу Python/Rust через Arrow C Data Interface. Неподдерживаемые вложенные Arrow-типы завершаются понятной ошибкой, а не неявной строковой сериализацией.
- `write_matrix` также принимает NumPy array и `memoryview` без дополнительного extra, если это двумерный C-contiguous native-endian buffer с primitive dtype: bool, signed/unsigned integer, float32 или float64. Object, string, datetime64, non-contiguous и big-endian buffers завершаются ValueError. Вход всё равно фиксируется snapshot при вызове.
- pandas index и Polars row index не записываются; MultiIndex завершается ValueError. Categorical/dictionary разворачиваются в соответствующий scalar, timestamp нормализуется как datetime, nested Arrow types завершаются ValueError. Decimal следует общему лимиту в 15 значащих цифр. Duplicate headers допустимы без Table, но Table с ними завершается ValueError. Пустой DataFrame с колонками записывает headers; DataFrame без колонок завершается ValueError.
- Везде, где принимается scalar, `None`, pandas `NA` и `NaT` записываются как blank с сохранением style; `clear()` дополнительно удаляет style, а пустая строка остаётся text. `blank=True` — явная запись blank в `write`. Bool записывается отдельно от number; NaN, infinity и числа (`int`, `float`, `Decimal`) с более чем 15 значащими цифрами завершаются ValueError. Excel serial date 60 читается как raw number со своим number format для точного round-trip.
- Чтение ячейки ленивое: `cell.value` всегда возвращает исходное строковое содержимое без загрузки метаданных (`""` для blank; expression для formula; URL назначения для link). `cell.type` возвращает `EMPTY`, `TEXT`, `NUMBER`, `BOOLEAN`, `DATE`, `DATETIME`, `FORMULA`, `LINK` или `ERROR`; для date/datetime оно по требованию читает только number format этой ячейки. После проверки type доступны типизированные свойства: `number`, `boolean`, `date`, `datetime`, `formula`, `link` и `error`; неподходящее свойство завершается TypeError. В частности, `cell.link` при `cell.type is not CellType.LINK` завершается TypeError. `date` и `datetime` возвращают соответственно `datetime.date` и `datetime.datetime`.
- `cell.formula` лениво читает metadata formula group и возвращает expression, `cached_value` и `has_cached_value`; cache может быть устаревшим. Обычная и shared formula публично не различаются; shared group при правке materialize в независимые formulas. Legacy array formula читается с её полным group range: операции, затрагивающие не весь range, завершаются ValueError, а `Range.clear()` полного range разрешён. Dynamic/spill formula изменяется или очищается только через anchor; запись в spill cell завершается ValueError. Создание array group через публичный API не входит в v1. Индекс formula groups строится только при обращении к `cell.formula` либо при операции, которую нужно проверить на пересечение с группой.
- Streaming reader принимает `path` или `bytes` и является context manager: файл по path закрывает библиотека, а bytes остаются во владении вызывающего кода. До чтения задаётся `BatchConfig` с 1-based `start_row`, `start_column`, обязательным `end_column`, положительным `batch_size` и `metadata`. V1 выдаёт только batches строк. `RowBatch` содержит `start_row` и `rows: tuple[tuple[BatchCell, ...], ...]`: до `batch_size` последовательных строк и все `BatchCell` между start/end column, включая blank cells и blank rows; последний batch может быть короче. Поток выдаёт строки от start_row до последней строки с ячейкой в выбранных колонках: blank gaps сохраняются, trailing blank rows не выдаются. `end_column` ограничивает выдачу и materialization, но XML ячеек правее всё равно последовательно пропускается. Batch содержит неизменяемые `BatchCell`, реализующие read-интерфейс `Cell`; `BatchCell.type` — тот же `CellType`, а мутации завершаются TypeError. `BatchCell.formula` содержит только expression, `cached_value` и `has_cached_value`, без formula-group metadata. `metadata=False` по умолчанию: hyperlinks не предзагружаются и читаются как TEXT. При `metadata=True` перед первым batch читаются hyperlinks выбранного листа: link получает тип LINK, `value` возвращает URL, а `link` — Link. Ошибка повреждённого или оборванного XLSX, обнаруженная поздно, возникает на следующей итерации; уже выданные batches не отзываются.
- `TableSpec` — изменяемый снимок всех параметров Excel Table: `headers: list[str] | None`, `header_first_row: bool`, name, style, range, sort key, totals и column formats. `headers` и `header_first_row=True` взаимоисключающие; длина headers равна ширине данных. Tables создаются вместе с данными через `write_dataframe(..., table=TableSpec(...))` или `write_matrix(..., table=TableSpec(...))`, либо над существующим диапазоном через `add_table(range, TableSpec(...))`. При явных headers `add_table` считает range телом данных, создаёт header row и сдвигает body вниз; `header_first_row=True` считает первой строкой range готовые headers. `TableSpec.sort_by` — единственная настройка сортировки: Ruxcel стабильно сортирует строки тела до создания Table. Ключ допускает только однородные TEXT, NUMBER, DATE, DATETIME или BOOLEAN; blank всегда в конце, Formula/Error/Link и смешанные типы ключа завершаются ValueError. Уже прочитанная Table доступна через `table(name)`, поиск — через `tables()`, а `top_left` возвращает левую верхнюю ячейку. `ExcelTable.spec` возвращает отсоединённый TableSpec; `ExcelTable.apply_spec(spec)` — единственный метод изменения и атомарно валидирует всю конфигурацию. `totals=None` убирает totals row, а пустой mapping totals завершается ValueError. `delete()` удаляет Table, её данные и форматирование. Изменение range не перемещает ячейки; пересечение с другой Table, merge или занятой totals row завершается ValueError. Переименование Table, являющейся Pivot source, обновляет имя источника у зависимых Pivot caches; удаление такой Table завершается ValueError. Прочитанный sortState сохраняется; это не общий API сортировки.
- `Range.clear()`, пересекающий Table, может очищать только body и не изменяет её range; пересечение header row, totals row или границы Table завершается `ValueError`. Для удаления Table предусмотрен только `ExcelTable.delete()`. Если Table — Pivot source, запись значений в её body разрешена, а `apply_spec` разрешает только не меняющие schema style и totals при неизменных range и columns. Переименование разрешено и обновляет зависимые Pivot caches; изменение range, headers или column formats, добавление/удаление столбцов и удаление Table завершаются `ValueError` до изменения.
- Pivot tables не создаются через публичный API. Существующие Pivot tables сохраняются при записи открытого Workbook и помечаются для refresh при следующем открытии Excel.
- Патчер изменяет только поддерживаемые OOXML-части исходного XLSX-пакета. Он сохраняет Pivot tables и sortState; перенос остальных неподдерживаемых артефактов не является гарантией API. Существующие style, relationship и package IDs не перенумеровываются; новые IDs и parts только добавляются. При добавлении или удалении поддерживаемого объекта патчер согласованно обновляет relationships и `[Content_Types].xml`; dangling relationship недопустима. Любая несогласованность исходного пакета завершается ошибкой до записи результата.
- У каждого поля Workbook IR ровно один reader-источник. При открытии книги значения ячеек поставляет calamine. Для листа без shared Formula выражения читает calamine. При наличии shared Formula все выражения этого листа читает адаптер OOXML. Он раскрывает относительные ссылки по фактическим участникам группы, сохраняя функции, строковые литералы и имена. Иначе при чтении выражения calamine может изменить имя функции или вызвать panic при разборе длинного имени с числовым суффиксом. См. [проверки shared Formula](../bug-fixes/issues/56-shared-formula-relative-references.md). Тип и наличие cache Formula, sheet identity, styles включая styled blanks, layout, Tables, sortState, Pivot metadata и ленивый индекс групп Formula определяются по OOXML. Записи объединяются только по `(SheetId, row, column)`, где SheetId определяется resolved package part URI, а не порядком sheet или dense range index.
- Структурные операции поддерживаются для Pivot с Pivot source в Excel Table. Если Pivot source — обычный cell range, затрагивающая его структурная операция завершается ValueError; запись значений внутри неизменного range разрешена и помечает Pivot для refresh.
- Template компилируется через `Workbook.open_template` / `Workbook.open_template_bytes` либо `Template.compile(workbook)` в неизменяемый snapshot Workbook IR, TemplateIndex и package origin; render возвращает независимый новый Workbook. Если шаблон был скомпилирован из открытого XLSX, результат render сохраняет независимое immutable происхождение пакета и записывается через OOXML Patcher.
- Template placeholders используют двойные скобки и поддерживают names и dotted paths. Вне блока доступен только `root`; внутри repeating rows поля элемента указываются явно как `item.name`, а общие поля — как `root.total`. Template Engine не вычисляет значения из элементов коллекции. Marker занимает отдельную непустую строку и удаляется при render; вложенные и пересекающиеся blocks запрещены, пустая коллекция удаляет block. Отсутствующие paths и некорректные repeating rows завершаются ошибкой; лишние context keys игнорируются. Повтор ограничен строками или соседними группами строк, но не произвольными прямоугольными регионами. Повтор не может пересекать merge или Excel Table, но может содержать Link: при копировании строки копируются display value и relationship. В текстовой интерполяции `None` становится пустой строкой, `bool` — `TRUE`/`FALSE`, `date` и `datetime` — ISO-8601 строкой; буквальные скобки задаются как `{{{{` и `}}}}`.
- Ячейка с единственным placeholder получает typed replacement; placeholder внутри текста даёт string interpolation. Formula placeholders выключены по умолчанию. При включении placeholder допускается только вне Excel string literal; scalar становится безопасным Excel literal, а raw formula syntax допускает только Formula. Placeholder внутри Excel string literal и malformed syntax завершаются ValueError. Render завершается ValueError, если formula находится внутри или ниже repeating block либо ссылается на его строки.
- Link template values принимают URL и необязательный display text. Запись обычного значения или clear в ячейку Link удаляет её relationship; при сортировке Link перемещается вместе с ячейкой.
- `Template.render` при повторе строк копирует values, styles, row heights, borders и number formats. Сгенерированный или изменённый Workbook запрашивает пересчёт formulas при следующем открытии Excel. Библиотека не пересчитывает cached value и не гарантирует его актуальность. Это правило распространяется на `render({})` без подстановок. При простом открытии и сохранении без правок настройки расчёта сохраняются. Явная запись прежнего значения или снятие закрепления могут запросить пересчёт ([77](../bug-fixes/issues/77-edited-formula-recalculation.md)).
- Новые Workbook используют date system 1900. Прочитанные Workbook сохраняют date system 1900 или 1904. Reader распознаёт DATE и DATETIME только по известным Excel date/time number formats. Serial 60, time-only, duration (`[h]:mm`) и значения вне диапазона Python остаются NUMBER; дробные секунды округляются до микросекунд. Фиктивная дата 1900-02-29 никогда не представляется как Python date. Naive datetime трактуется как UTC и перед записью нормализуется в timezone Workbook; aware datetime нормализуется так же.
- Публичные ошибки используют стандартные TypeError, ValueError и OSError; предупреждение сообщает о неподдерживаемых артефактах. Ошибка неверного публичного входа содержит operation и, когда применимо, sheet и address или range; она не допускает Rust panic. Проверки адресов, ranges, имён листов и Tables, размера formula и границ Worksheet выполняются до изменения Workbook. `OpenOptions` объединяет настройки открытия, включая warning и `LoadLimits`. Defaults limits: 100 MiB сжатого XLSX, 1 GiB распакованных parts, compression ratio 100:1 и XML depth 128. Пользователь может увеличить limits для доверенных файлов, но не отключить проверки полностью; превышение limit завершается OSError до materialization.
- Compatibility verification покрывает контролируемые template и regression files: values, formulas, styles, merges, dimensions, Tables, sortState и сохранение Pivot tables.

## Матрица scope и приёмки

| Возможность | Create | Read | Edit | Render | Ограничение и acceptance check |
|---|---:|---:|---:|---:|---|
| Workbook, cells, styles, layout, Range | ✓ | ✓ | ✓ | ✓ | public bytes round-trip проверяет values, formulas, styles, merges и dimensions |
| Excel Table | ✓ | ✓ | ✓ | ✓ | fixture проверяет range, headers, totals, style и physical sort из TableSpec |
| Conditional formatting | — | preserve | preserve | preserve | правила сохраняются без API чтения, создания или изменения |
| Pivot table и sortState | — | ✓ | preserve | preserve | открытый XLSX сохраняет parts и запрашивает refresh; создание и изменение Pivot исключены |
| Template | — | через Workbook.open_template | — | ✓ | controlled-template fixture: typed replacement, interpolation, blocks и ошибки context |
| Batch / DataFrame / Arrow / buffer | ✓ | — | — | — | fixture проверяет scalar mapping, limits, extras и snapshot входа |
| Streaming reader | — | ✓ | — | — | RowBatch fixture проверяет gaps, metadata и закрытие ресурса |
| Неподдерживаемый OOXML | — | warning | best-effort | best-effort | нет гарантии сохранения charts, slicers, ActiveX, external connections и drawings |

### Возможность после v1

- Публичное чтение, создание и изменение conditional formatting: правила,
  диапазоны, формулы и визуальные стили. В v1 правила сохраняются без изменений.

## Implementation Requirements

- Обязательный toolchain: `uv` для управления Python-окружением, зависимостями
  и запуска инструментов проекта; `maturin` для сборки и локальной установки
  Python-пакета с Rust-extension и сборки wheels; `PyO3` для bindings между
  Python API и Rust-core.
- При реализации, рефакторинге и ревью Python-кода обязательно читать и применять
  [code-py](/home/olshansky/.codex/skills/code-py/SKILL.md), а при написании,
  изменении и ревью Python-тестов —
  [test-py](/home/olshansky/.codex/skills/test-py/SKILL.md), включая обязательную
  разметку Arrange / Act / Assert. Эти стандарты относятся к Python-коду и тестам.
- Применять Clean Architecture: зависимости направлены от внешних adapters
  к application/domain; Workbook IR и предметная логика не зависят от PyO3,
  файлового I/O и конкретных reader/writer backend-ов. Python ports определяются
  узкими `Protocol`, зависимости собираются в composition root. Границы слоёв
  сохраняются и при оптимизации Rust-core.
- Для Rust-кода главный приоритет — максимальная оптимизация производительности.
  Вербозный код и более сложная внутренняя реализация допустимы, если дают
  доказанный выигрыш; краткость кода не должна ограничивать такую оптимизацию.
  При этом сохраняются корректность, публичные контракты и согласованная
  семантика операций.
- Каждая оптимизация Rust должна быть рабочей и доказанной: проверки корректности
  подтверждают эквивалентность результата, включая значимые граничные случаи,
  а воспроизводимые benchmarks сравнивают baseline и оптимизированный вариант
  в release-сборке на одинаковых репрезентативных данных и в одинаковом окружении.
  Фиксировать команды, данные, версии инструментов, условия и результаты повторных
  замеров времени и/или памяти по цели оптимизации, включая выявленные trade-offs.
  Код проверок и benchmarks сохранять в репозитории. Оптимизация без подтверждения
  корректности и измеримого выигрыша не принимается; предположение об ускорении
  доказательством не является.
- Для Git-коммитов действуют инструкции репозитория и явные указания владельца
  в текущей сессии. Это правило не касается операции `Workbook.commit()`.

## Testing Decisions

- Высший test seam — публичный Python Workbook API: тест создаёт или открывает Workbook, выполняет публичные операции, сохраняет в bytes, открывает их снова и проверяет наблюдаемую модель Excel. Это основной seam, исключающий зависимость от внутренностей OperationLog или IR.
- Небольшие behavior-тесты покрывают проверку единственного alias, timezone normalization, полную очистку, очистку merge, семантические форматы, RGB normalization theme/indexed/tint color, невалидные Style values, `Style` с `UNSET`, immutable `Style.apply`, `KeyError` для отсутствующего named style, свёртывание `write()` + `set_named_style()` и невалидную форму matrix.
- Batch-тесты покрывают сортировку Table при записи matrix и DataFrame, SortKey по header name и индексу, Arrow scalar conversion, null, отсутствие каждого optional extra, перекрывающиеся ленивые style-block Range и превышение лимитов Worksheet.
- Round-trip fixtures покрывают контролируемые XLSX со styles, включая row/column styles, dimensions, formulas, Tables, sortState и Pivot tables. Pivot fixture проверяет сохранение частей и запрос refresh после save.
- Для созданных и отредактированных файлов обязательна независимая автоматическая проверка ZIP/XML: package parts существуют, content types и relationships согласованы, а dangling relationships отсутствуют. Одинаковые ключевые сценарии выполняются через writer новой книги и OOXML Patcher, включая no-op open/save и повторный save.
- Для релизной приёмки вручную открыть в desktop Excel созданные и отредактированные fixtures: убедиться в отсутствии repair dialog, проверить пересчёт formulas, refresh Pivot tables и сохранение Tables, styles, merges и dimensions. Результат каждого пункта фиксируется в release checklist.
- Отдельный Excel fixture для `insert_rows` фиксирует фактическое поведение desktop Excel для merge ranges, hyperlinks и freeze panes при вставке перед, внутри и после затронутого диапазона. Реализация должна совпасть с fixture; результаты фиксируются в release checklist.
- Template-тесты покрывают typed replacement, interpolation, dotted paths, отсутствующие ключи, игнорируемые лишние ключи, повтор групп строк, безопасную подстановку formulas и links.
- Streaming-тесты проверяют, что `scan_batches` — закрываемый read-only iterator без создания Workbook IR: он читает только прямоугольные `RowBatch(start_row, rows)`, применяет 1-based start/end column к выдаче, сохраняет blank cells и gaps между релевантными строками, но не выдаёт trailing blank rows и не materializes values правее end column. Он выдаёт Formula как expression с optional cached value без formula-group metadata и закрывает ресурс при досрочном выходе. Отдельно проверяются оба режима metadata: TEXT без prefetch и LINK с URL при `metadata=True`, а также ячейки только правее end column в дальней строке. Тесты чтения ячеек проверяют ленивую загрузку number format и formula-group metadata. Для control fixtures фиксируются пиковая память и latency первой строки.
- Для WriteBlock и materialization фиксируются baseline пиковых памяти и времени на контролируемых fixtures. До появления воспроизводимых измерений числовой лимит не вводится; изменения не должны ухудшать зафиксированный baseline без документированного обоснования.
- До измерений завершаются работы по коду и проверка установленного API,
  затем ручная приёмка и сверка вставки строк. Внутренние baseline входят
  в общую приёмку 40. После неё возможны парные сравнения и оптимизации.
  Если проверка выявляет нарушение контракта, сначала исправить и заново
  проверить затронутую часть, затем измерить актуальную ревизию.

## Out of Scope

- Полный OOXML round-trip или byte-for-byte сохранение произвольных XLSX-пакетов.
- Сохранение или создание charts, slicers, ActiveX controls, external connections и неподдерживаемых drawings.
- Создание, чтение, изменение и шаблонная подстановка изображений.
- Создание, изменение и применение фильтров Excel Table.
- Создание, чтение, изменение и сохранение defined names и data validation.
- Создание или изменение новых Pivot tables через публичный API.
- Произвольные прямоугольные repeating template regions.
- Вычисление formulas внутри библиотеки.
- Формулы в повторяемых строках шаблона.
- Поддержка reader-ом форматов, отличных от XLSX, как гарантия round-trip редактирования.

## Further Notes

- Lower-layer unit tests стоит добавлять лишь там, где публичный bytes round-trip seam не локализует сбой.

### Архив закрытых замечаний — 2026-09-06

Ниже сохранено исходное ревью как обоснование действующего контракта, а не как
backlog. Все FN закрыты последующими нормами этой спецификации. Метки P1/P2
показывают исходный риск, а не текущий статус. Старые ссылки на отсутствующий
дизайн удалены; нормативными источниками остаются эта спецификация, `CONTEXT`
и ADR-0001/ADR-0002. Ссылки на строки относятся к состоянию документов до
добавления ревью.

| Группа FN | Где закреплено решение |
|---|---|
| 01–06, 08–09 | Модель состояний Workbook, правила значений и Style, `OperationLog`, snapshot batch-входов и атомарный save |
| 10–15 | Контракты Excel Table, Pivot source, `Range.clear`, сортировки, `insert_rows` и Excel fixtures |
| 16–17 | Фильтры исключены из v1; чтение и изменение formula groups определены |
| 18–20, 22 | Template grammar, интерполяция, Formula и Link lifecycle |
| 21, 28–29 | Image, defined names и data validation исключены из v1 |
| 23–25 | Scalar mapping, date system и DataFrame/buffer adapters |
| 26–27 | Streaming API и разделение calamine/OOXML reader |
| 30–31 | `LoadLimits`, диагностические ошибки, ZIP/XML-проверка и acceptance через Excel |
| 32 | Матрица scope и приёмки выше |

#### Состояние Workbook, операции и сохранение

**FN-01 [resolved; P1] Чтение после отложенной записи.**
Основание: Design:86–110, 211–215; spec: stories 2, 34 и Implementation Decisions
об OperationLog. Чтение значений и формул требуется, но показан только write API,
а журнал применяется при save. Вопрос: что возвращает чтение A1 после
`write("A1", number=1)`, и какие range/name/style видит handle до сохранения?
Предложение: описать минимальный публичный read API и единое логическое состояние
с учётом уже вызванных операций; чтение не должно требовать save. Закрепить
проверки `write → read`, `clear → read`, `resize → read` и равенство наблюдаемой
модели до и после сериализации.

Решение от 2026-09-06: публично наблюдаемое состояние — `base IR + OperationLog`.
Журнал допускает оптимизацию, но все reads и handles видят его наложение до save;
операция сначала полностью валидируется, затем фиксирует snapshot входа.

**FN-02 [resolved; P1] Владение отложенными входными данными.**
Основание: Design:194–215, 228–253. Между `write_matrix(rows)` и save пользователь
может изменить список/NumPy buffer; RecordBatchReader может быть исчерпан или
дать ошибку на позднем batch. Для потока заранее неизвестной длины нельзя
проверить итоговые лимиты без его чтения. Вопрос: в какой момент фиксируются
данные и кто владеет ими до повторного save? Предложение: определить snapshot
для изменяемых входов, момент потребления stream, удержание владельцев buffers
и откат всей batch-операции при ошибке. Для потоков явно учесть Arrow C Stream
Interface, а не только C Data Interface: stream и полученные batches имеют
раздельные lifetimes. Проверить изменение/удаление исходного объекта, ошибку
последнего batch и повторный save. Источники:
[Arrow C Data Interface](https://arrow.apache.org/docs/format/CDataInterface.html),
[Arrow C Stream Interface](https://arrow.apache.org/docs/format/CStreamInterface.html).

**FN-03 [resolved; P1] Повторный save и атомарность ошибок.**
Основание: Design:88–93, 317–327, 370–378; spec: стандартные ошибки API.
Если save применяет журнал к IR, повторное применение может второй раз вставить
строки или изменить Table. Ошибка записи поверх source может повредить исходник.
Предложение: зафиксировать, что одинаковое логическое состояние многократно
сериализуется с одинаковой семантикой, а неудачная операция/save не оставляет
частичных изменений. Для path-based save записывать результат во временный
файл рядом с целью и заменять цель после успешного завершения; для bytes
сохранить обещание отсутствия временных файлов. Проверки: `save → save`,
`save → edit → save`, `to_bytes → save`, сбой записи и save поверх source.

**FN-04 [resolved; P1] Выбор writer при рендере шаблона.**
Основание: Design:40–50, 284–293, 370–378, 418–427; ADR-0002.
Template концептуально содержит Workbook + TemplateIndex и возвращает новый
Workbook, но сохранение Pivot требует исходного OOXML-пакета. Вопрос: как
результат render сохраняет происхождение и исходные package parts, чтобы не
попасть в путь rust_xlsxwriter для новой книги? Предложение: явно закрепить
принадлежность исходного пакета Workbook и её сохранение при render;
неизменяемый Template не должен разделять изменяемое состояние результатов.
Проверка: два render одного загруженного шаблона с Pivot, независимое изменение
результатов и сохранение каждого, в том числе после освобождения Template.

**FN-05 [resolved; P1] Инварианты патчинга общих OOXML-частей.**
Основание: Design:329–388; spec: решения об OOXML Patcher.
Обещание менять только поддерживаемые части не определяет, как интернированные
StyleId соотносятся с исходными индексами и как новые строки, листы и Tables
получают package IDs. Перенумерация общих записей может изменить
содержимое листов, которые патчер не переписывал.
Предложение: описать сохранение/согласованное отображение исходных style/string
индексов, уникальность part names и relationship IDs, обновление relationships
и content types при добавлении/удалении объектов. Проверить изменение одного
листа при общих стилях/строках с другим, добавление листа в открытую книгу,
удаление Table и отсутствие висячих ссылок. Это конкретизация ADR-0002,
а не требование полного OOXML round-trip.

**FN-06 [resolved; P1] Приоритет форматов alias и существующего style.**
Основание: Design:77–81, 132–145, 415–416.
Одновременно обещаны применение формата alias и неизменность number format
при замене значения. Вопрос: что происходит при `money=10` в ячейку с форматом
даты либо `date=...` в ячейку General; считается ли alias явным запросом смены
формата? Предложение: задать одну таблицу приоритетов для существующего стиля,
alias/defaults и переданного style; отдельно описать typed replacement шаблона
и batch inference. Проверить новые и открытые ячейки, включая запись `text`
поверх даты и `number` поверх money.

**FN-07 [resolved] Вложенный Style не различает пропуск, reset и замену.**
Основание: Design:390–406; spec: story 10.
В `Style(font=Font(bold=True))` неясно, сохраняются ли имя, размер и цвет
существующего Font или заменяются его defaults. Также нет способа однозначно
отличить «не менять» от «сбросить свойство».
Решение: `UNSET` не меняет поле, `None` сбрасывает его, а вложенный value object
patch-ится рекурсивно. При `set_style` все `UNSET` означают Excel default. При
интернировании учесть
все сохраняемые поля исходного стиля, в том числе theme/tint и наследование,
либо явно ограничить поддерживаемые стили. Проверить частичное включение bold
на цветном шрифте и явный сброс number format.

**FN-08 [resolved; P1] Семантика merge/unmerge.**
Основание: Design:99–110, 264–269, 409–416.
Не задана судьба значений и стилей неякорных ячеек, повторного merge и записи
внутрь merge. Например, если диапазон уже merged до журнала, удаление новой
пары merge/unmerge может оставить исходный merge вместо его снятия; если merge
удаляет данные, пара также не тождественна отсутствию операций.
Предложение: сначала определить preconditions, пересечения с Tables и
семантику неякорных ячеек, затем разрешать сокращение только при доказанном
восстановлении исходного состояния и сохранении ошибок. Проверить исходно
merged/unmerged диапазоны, непустые B1:C1 и `merge → clear → unmerge`.

**FN-09 [resolved; P2] Семантика WriteBlock и границы памяти.**
Основание: Design:228–253. Одной операции в журнале недостаточно для экономии
памяти: writer или сортировка могут материализовать весь блок; «только
затронутые ячейки» может означать все ячейки при style на весь блок.
Предложение: описать единое наложение блоков, clears и style patches, которым
пользуются чтение, оба writer-а и TemplateIndex. Сначала проверить корректный
последовательный путь, затем сравнить с оптимизированным на `block → block`,
`block → clear → patch_style → write` и разреженном листе. Отдельно измерять
пиковую память и время при сохранении и сортировке; не считать число
Python-вызовов доказательством bounded-memory обработки.

#### Tables, Pivot tables, формулы и структурные изменения

**FN-10 [resolved; P1] Excel Table как источник Pivot.**
Основание: Design:187–191, 348–359; spec: Pivot source и Tables.
Разрешены структурные изменения Table без разделения добавления строк,
переименования Table, удаления/перестановки колонок и удаления самого источника.
Refresh не определяет новую схему полей и не восстанавливает удалённый источник.
Предложение: составить матрицу разрешённых операций для каждого вида источника;
при rename обновлять ссылку на имя, при изменении схемы либо согласованно
менять зависимости, либо выдавать ValueError до изменений. Учесть несколько
Pivot с общим cache, source через defined name и неподдерживаемые external
sources. Проверять не только наличие Pivot parts, но связь с действительным
источником и refresh именно cache. Источники:
[WorksheetSource](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.spreadsheet.worksheetsource?view=openxml-3.0.1),
[PivotCacheDefinition.RefreshOnLoad](https://learn.microsoft.com/en-us/dotnet/api/documentformat.openxml.spreadsheet.pivotcachedefinition.refreshonload?view=openxml-3.0.1).

**FN-11 [resolved; P1] Полная очистка и зависимые объекты.**
Основание: Design:255–269, 348–351; spec: stories 13–14, 22.
Worksheet.clear удаляет Tables, но Pivot tables должны сохраняться. Очистка
source-листа может оставить Pivot без Table, а очистка
листа с выводом Pivot — оставить объект, который вновь заполнит лист при
refresh. Для Range.clear не описаны headers/totals Table и частично
пересекающиеся merges.
Предложение: определить отказ либо согласованное удаление зависимостей для
каждого случая; сохранить предусмотренную политикой clear семантику, не
подменяя её удалением только values. Уточнить очистку hyperlinks. Проверить
clear источника Pivot, его output и части header row Table.

**FN-12 [resolved; P1] Контракт сдвига formulas.**
Основание: Design:217–219, 302–304, 485–499.
Копирование строки шаблона, вставка строк и сортировка — разные преобразования.
Для формулы `=B2*$F$1` не определено, какие ссылки меняются при каждом из них,
как меняются ссылки с других листов и structured references. Отсутствие
вычислителя не снимает необходимость разбирать поддерживаемые ссылки.
Предложение: определить поддерживаемую грамматику и правила отдельно для copy,
insert и sort: относительные/абсолютные/смешанные ссылки, quoted sheet names,
диапазоны, names, Tables. Для затронутой неподдерживаемой конструкции явно
отказывать, а не делать строковую замену адресов. Проверить и формулы внутри
переносимых строк, и внешние формулы, ссылающиеся на них. Различие move/copy
описано в [документации Excel](https://support.microsoft.com/en-US/Excel/move-or-copy-a-formula-in-excel).

**FN-13 [resolved; P1] Повтор строк и связанные объекты.**
Основание: Design:271–304, 485–487, 501–507.
Перечень сдвига ограничен merges, Tables, formulas и names, хотя v1 включает
freeze panes, hyperlinks, sortState и Pivot. После
расширения блока эти объекты могут остаться у старых строк.
Предложение: задать одну таблицу поведения при вставке/удалении/копировании
строк для всех поддерживаемых объектов: links, sort refs, Pivot source/output,
pane coordinates.
Для пересечения границы повторяемой группы merge или Table определить
расширение либо ошибку. Проверить два последовательных блока, объект ниже
блока и объект, пересекающий его границу.

**FN-14 [resolved; P2] Жизненный цикл Table и инварианты диапазона.**
Основание: Design:170–219, 409–413; spec: story 19.
Пример создаёт Table только через DataFrame; нет контракта получения уже
прочитанной Table и создания над существующим range. Неясно, включает ли
resize headers/totals, перемещает ли данные или только границы, что добавляется
при `set_totals_row(True)` и как выбирается функция итогов.
Предложение: описать минимальные операции получения/создания и эти правила,
поведение пустого набора, `headers=False`, повторяющихся/пустых headers,
изменения ширины и пересечения с другой Table/merge. Handle должен иметь
стабильную идентичность при rename и понятную ошибку после удаления.
Проверить resize в обе стороны, занятые ячейки под totals и rename → set_filter.

**FN-15 [resolved; P2] Настройка сортировки и порядок типов.**
Основание: Design:181–185, 217–219, 244–246.
`write_dataframe(sort_by=...)` и `TableSpec.sort_by` могут задавать разные
порядки. Для смешанной matrix не определены сравнения string/number/date,
NaN, ExcelError и Formula; cached value для формулы не гарантируется.
Предложение: отклонять конфликтующие sort_by, задать поддерживаемые типы ключей,
базу числового индекса, порядок null при descending и отсутствие сортировки
header/totals. Формульный ключ без согласованного значения должен давать
понятный отказ, а не скрыто сортироваться по тексту формулы. Указать, какие
стили и metadata перемещаются с записью. Проверить несколько ключей,
стабильность одинаковых значений и весь поток RecordBatchReader, а не каждый
batch отдельно.

**FN-16 [resolved] Фильтры Excel Table исключены из v1.**
Решение от 2026-09-06: публичные Table filters исключены из первого релиза.
`sortState` остаётся compatibility-метаданными прочитанной Table и сохраняется
без публичного API для применения filter criteria.

**FN-17 [resolved] Контракт чтения и изменения Formula groups.**
Решение от 2026-09-06: `cell.value` всегда строковый и не требует metadata;
типизированные accessors читают только нужные данные. Formula metadata и индекс
групп ленивы. Shared formulas materialize при правке; legacy array groups можно
очистить только целиком, а dynamic/spill — только через anchor. `cached_value`
может отсутствовать или быть устаревшим; генератор запрашивает пересчёт в Excel.

#### Шаблоны и типы значений

**FN-18 [resolved; P1] Грамматика и scope repeating rows.**
Основание: Design:284–293, 461–489; spec: stories 23–27.
Не определено, входят ли строки markers в результат, разрешены ли данные рядом
с marker, вложенные блоки и повтор одного имени; непонятен поиск `name` внутри
items при наличии одноимённого root key. Также не описан результат пустого
списка и правила сдвига TemplateIndex после первого блока.
Предложение: задать размещение markers, item/root lookup, разрешённость nesting
и точный результат для 0/1/N элементов, включая соседние группы строк.
Валидация должна учитывать item-local paths и сообщать sheet/address/path и
индекс элемента; отсутствие пути не равно явному None. Проверить пустой items,
непарные/пересекающиеся markers и два блока с разной длиной.

**FN-19 [resolved; P2] Компиляция Template и правила интерполяции.**
Основание: Design:284–293, 429–473.
Показан render, но не создание Template из пути, bytes и Workbook. При
изменении исходного Workbook однократный индекс может устареть. Не заданы
escaping буквальных `{{ ... }}`, malformed placeholders, пробелы вокруг
единственного placeholder и представление None/date/bool в тексте.
Предложение: описать один способ компиляции в неизменяемый snapshot и правила
поддерживаемых context-объектов: mapping, DTO attributes, dotted paths без
выполнения выражений. Определить детерминированную текстовую интерполяцию и
отказ от неподдерживаемых значений. Проверить изменение Workbook после
компиляции, строку с буквальными скобками и отличие `{{ x }}` от текста вокруг.

**FN-20 [resolved; P1] Безопасная подстановка в Formula.**
Основание: Design:496–499; spec: story 29.
Экранированный Excel literal нельзя одинаково подставлять в позицию выражения
`=IF(A1={{ x }},1,0)` и внутрь строкового литерала `="{{ x }}"`.
Не определены None/date/datetime literals и поведение Formula/Link при
обычной строковой интерполяции.
Предложение: ограничить placeholders в формулах позицией целого literal либо
явно разобрать допустимые контексты; raw syntax принимать только как Formula.
Проверить кавычки, переносы строк, значение, похожее на закрытие функции, и
формулу с literal-текстом `{{ ... }}` при выключенном render_formulas.
Обычные text/context строки, начинающиеся с `=`, должны оставаться текстом
во всех write/batch/template путях, если Formula не задана явно.

**FN-21 [resolved] Image исключён из v1.**
Решение от 2026-09-06: `Image` исключён из первого релиза, включая Template
Engine. Поддержка потребовала бы отдельной модели drawings/media/anchors и
relationships в обоих writer-ах; она не входит в согласованный scope.

**FN-22 [resolved; P2] Жизненный цикл Hyperlink.**
Основание: Design:129, 255–269, 501–505.
Есть alias link и typed Link с отдельным display text, но нет правил чтения
links, замены ссылки обычным text и переноса при sort/repeat. Если relationship
живёт отдельно от значения, новая надпись может оставить старый переход.
Предложение: определить разделение display value и target, допустимые internal/
external ссылки, поведение записи, clear и стилей. Проверить `link → text`,
`text → link`, `link → clear`, ссылку на другой Worksheet и повтор строки.
Чтение ссылки не должно автоматически обращаться к её target.

**FN-23 [resolved; P1] Числовые и null-преобразования.**
Основание: Design:114–147, 200–203, 232–242, 449–451.
Общее слово «числа» не определяет большие int/uint64, Decimal и money, NaN/Inf,
pandas NaT/NA и bool как подтип int. Blank, пустая строка и clear имеют разные
последствия для формул и сохранения стиля; способ записи blank через write
с одним alias не показан.
Предложение: задать единую таблицу типов для scalar/batch/template путей,
явный отказ или документированное округление при потере точности; не превращать
значения в строки без запроса. Определить None как запись blank с согласованной
политикой стиля, отдельно от clear. Проверить 16+ значащих цифр, Decimal,
NaN/Inf, bool и None поверх styled cell. Excel указывает точность 15 цифр:
[Excel specifications and limits](https://support.microsoft.com/en-US/Excel/excel-specifications-and-limits).

**FN-24 [resolved; P2] Date system и чтение дат.**
Основание: spec: date system; CONTEXT: Date system; Design:77–81, 132–134.
Запрет представлять 1900-02-29 как Python date не определяет результат чтения
serial 60 и его round-trip. Также не задано, как отличать число от даты по
number format и что делать с time-only/duration, subsecond timestamp и
значением вне диапазона. Naive datetime назван UTC, но пример datetime.now()
обычно выражает локальное время вызывающей стороны.
Предложение: описать публичные read-типы, сохранение serial/date system и
политику потери точности; уточнить, проходит ли naive значение преобразование
из UTC в timezone Workbook. Проверить serial 59/60/61, 1904, время около полуночи
с переходом даты, DST у aware datetime и отсутствие влияния timezone машины.

**FN-25 [resolved; P2] Контракты DataFrame/buffer adapters.**
Основание: Design:194–203, 232–246.
Не задано, экспортируется ли pandas index/MultiIndex, что происходит с duplicate
columns, categorical/dictionary, decimal, nullable и timestamp units/timezones.
У NumPy/memoryview существенны dtype, размерность, strides, endian и writable
buffer; обещание быстрого пути не определяет допустимые входы.
Предложение: перечислить поддерживаемые schemas и правила headers/index,
явно отклонять остальные; согласовать scalar mapping с FN-23/FN-24. Проверить
эквивалентность pandas/Polars/Arrow для одинаковых данных, sliced/non-contiguous
buffer, нулевое число строк/колонок и ошибку в позднем batch. Отдельно определить,
обязателен ли pyarrow для всех пользователей или только соответствующих adapters.

#### Reader, совместимость и приёмка

**FN-26 [resolved] Streaming read через прямоугольные row batches.**
Решение от 2026-09-06: `scan_batches` читает XLSX cell stream без Workbook IR
и выдаёт `RowBatch(start_row, rows)` с неизменяемыми BatchCell. Обязательный
`end_column` ограничивает materialization, не обещая остановить последовательный
разбор XML правее этой колонки. Память — O(batch + shared strings + styles).
Blank gaps внутри выбранного диапазона сохраняются, trailing blanks не выдаются.
Formula group metadata в stream не входит; hyperlinks загружаются только при
`BatchConfig.metadata=True`. Источник закрывается context manager-ом.

**FN-27 [resolved; P2] Граница calamine и собственного OOXML reader.**
Основание: Design:329–339; spec: reader decision.
Для каждого объекта не указан источник истины при совмещении values/formulas
из calamine со styles/metadata из XML. Сопоставление по позиции в массиве
вместо адресов может потерять styled blank cells и пустые строки; XML parts
нельзя отождествлять с порядковым номером листа.
Предложение: составить короткую таблицу «поле IR → reader → правило объединения»
по sheet identity и абсолютной координате; зафиксировать версии crates.
У calamine уже документированы чтение Tables, merges, hyperlinks и Pivot
metadata — сначала оценить пригодность этих API, дописывать только недостающие
данные, сохраняя независимость публичной модели:
[calamine Xlsx](https://docs.rs/calamine/latest/calamine/struct.Xlsx.html).
Проверить пустые styled cells, пропуски строк и нестандартные sheet part names.

**FN-28 [resolved] Defined names исключены из v1.**
Решение от 2026-09-06: defined names полностью исключены из первого релиза.

**FN-29 [resolved] Data validation исключена из v1.**
Решение от 2026-09-06: data validation полностью исключена из первого релиза.

**FN-30 [resolved; P2] Лимиты и ошибки публичных входов.**
Основание: Design:147, 239–240; spec: стандартные исключения.
Проверяются matrix и число aliases, но не описаны addresses/ranges, sheet/Table
names, длины строк/formulas, расширение при render/totals и повреждённый XLSX.
Для загрузки пользовательских bytes отсутствует политика ограничений ZIP/XML.
Предложение: зафиксировать единые проверки на границе Python/Rust и перевод
ошибок в TypeError/ValueError/OSError с sheet/address/operation, без Rust panic.
Учесть лимиты после всех расширений, размер распакованных parts и отказ от
автоматического разрешения внешних XML/package ссылок. Проверить отрицательные
индексы, выход за XFD/последнюю строку, malformed ZIP/XML, неверные IDs и
превышение лимита последним batch. Ограничения Excel:
[официальная таблица](https://support.microsoft.com/en-US/Excel/excel-specifications-and-limits).

**FN-31 [resolved; P1] Проверка совместимости bytes round-trip.**
Основание: spec: Testing Decisions, особенно первый пункт и Pivot fixture;
Design:527–529. Собственные reader и writer могут одинаково ошибаться, а
сохранённые Pivot parts — иметь повреждённые связи. Также тест «создать →
сохранить» проверяет другой writer, чем «открыть → изменить → сохранить».
Предложение: сохранить публичный seam основным, но дополнить независимой
проверкой ZIP/XML relationships и fixtures, созданными в Excel; для ключевых
сценариев проверить открытие без repair, recalculation и Pivot refresh в Excel.
Одинаковые feature-сценарии прогонять через оба writer-а, отдельно проверять
no-op open/save, повторный save и взаимодействия из FN-01–FN-30. В отчёте
отличать статическую проверку пакета от реально выполненной проверки в Excel.

**FN-32 [resolved] Сводный scope, обещания round-trip и критерии готовности.**
Основание: Design:149–327, 380–381, 509–534; spec: Status и Testing Decisions;
ADR-0001. Сводный список v1 не перечисляет ряд уже обязательных возможностей:
repeating rows, errors, streaming и Arrow.
Перечень поддерживаемого edit scope также не говорит, сохраняются ли все эти
объекты при открытии. Понятие «контролируемый шаблон» не задаёт проверяемого
набора возможностей; текст warnings не различает сохранение и редактирование.
Предложение: добавить единую компактную матрицу «feature → read/create/edit/
render → limitation → acceptance check», включая минимальные Python/platform
версии и установку wheel с опциональными adapters. Согласованный scope ADR-0001
сохранить; реализацию можно упорядочить внутри релиза: значения и оба writer-а,
далее зависимости Tables/Pivot/formulas, затем templates/batch/оптимизации.
До устранения P1 пересмотреть обоснованность `ready-for-agent` для всей задачи;
в рамках этого ревью статус оставлен без изменения.

Решение от 2026-09-07: `Матрица scope и приёмки` выше — единый нормативный
перечень возможностей, ограничений и acceptance checks первого релиза.
