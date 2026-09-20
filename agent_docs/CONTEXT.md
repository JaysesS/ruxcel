# Ruxcel

Python-библиотека с Rust-core для создания, чтения и best-effort редактирования
Excel-книг. Единый публичный API не зависит от backend-а чтения или записи.

## Language

**Workbook**:
Excel-книга, состоящая из явных листов и общих настроек. Не имеет неявного
active sheet.
_Avoid_: файл, документ

**ReadWorkbook**:
Неизменяемое представление открытой Excel-книги, предназначенное только для
чтения ячеек и листов.

**Worksheet**:
Явно выбранный лист Workbook, которому принадлежат операции над ячейками и
диапазонами.
_Avoid_: страница

**Workbook IR**:
Собственная промежуточная модель Workbook, не зависящая от OOXML reader-а или
writer-а.
_Avoid_: backend model

**Best-effort edit**:
Изменение поддерживаемых частей исходного XLSX-пакета после чтения. Оно
сохраняет Pivot tables и sortState, но не гарантирует совместимость остальных
неподдерживаемых OOXML-артефактов и сообщает о них предупреждением при открытии.
Предупреждение включено по умолчанию и отключается настройкой открытия.

**Formula**:
Неизменяемое содержимое ячейки из выражения Excel и необязательного cached
value. Отсутствующий cache отличается от пустой строки; cached value не
считается актуальным результатом вычисления и не может быть Formula или Link.

**Link**:
Ячейка с URL либо внутренней Excel-ссылкой и необязательным display text.
Если display text отсутствует, отображается URL.

**Cell read view**:
Ленивое представление ячейки. `value` всегда возвращает исходное строковое
содержимое, а `type` и подходящее типизированное свойство (`date`, `datetime`,
`formula` и другие) читают только необходимые метаданные ячейки.

**Formula group**:
Связанная Excel-группа array либо dynamic/spill formula. Legacy array group
можно очистить только целиком; dynamic/spill formula изменяется только через
anchor. Shared formula не является публичным видом Formula и разворачивается
в независимые formulas при правке.

**BatchCell**:
Неизменяемая, независимая read-версия Cell, возвращаемая streaming reader-ом.
Она не связана с Workbook IR и не поддерживает изменения. При
`BatchConfig.metadata=True` hyperlink распознаётся как LINK; без него это TEXT.
Formula даёт expression и cached value, но не metadata formula group.

**RowBatch**:
Прямоугольная порция streaming reader-а: начальный номер строки и tuple строк
из BatchCell в выбранном диапазоне колонок. Blank gaps сохраняются, trailing
blank rows не являются частью потока.

**WriteBlock**:
Неизменяемый snapshot прямоугольной batch-записи в журнале Workbook. При первом
чтении пересекающейся Cell, пересекающейся mutation либо перед commit/сериализацией
он materialize целиком.
_Avoid_: lazy cell write, partial block

**Date system**:
Система преобразования Excel serial dates. Новые Workbook используют 1900,
прочитанные сохраняют исходную 1900 или 1904 систему; фиктивная дата 1900-02-29
не представляется Python date. Timezone по умолчанию — UTC: naive datetime
считается UTC, aware datetime сначала переводится в timezone Workbook.

**Style**:
Неизменяемый value object форматирования. Поля `Style` и его вложенных частей
могут иметь значение `UNSET`, которое означает отсутствие изменения при patch.
`cell.style` возвращает полный прямой Style без `UNSET`, включая Excel defaults,
но не вычисляет визуальный эффект Table или conditional formatting.
`Style.apply(patch)` возвращает новый Style по тем же рекурсивным правилам.
Пустой `Style()` — no-op только для patch; полного no-op style нет, а сброс
выполняется через `Style.default()`.
Только Cell читает style: Range предоставляет лишь операции применения стиля.
Его внутреннее хранение и StyleId не входят в публичную модель. V1 включает
font, fill, border, alignment и number format, но не protection. `Color` —
неизменяемый value object для style colors. Theme, indexed, tint и прочие
не редактируемые поля сохраняются из открытого XLSX, пока не заменяется
соответствующее поле стиля. Theme/indexed/tint color при чтении нормализуется в
RGB; его исходная форма остаётся при patch, не меняющем color, но
материализуется в RGB при set_style или повторном применении Style. Стили строк
и колонок сохраняются при round-trip, но не имеют публичного API.
`Color.hex("#RRGGBB")`, `Color.rgb(r, g, b)` и `Color.rgba(r, g, b, a)`
нормализуют непрозрачный цвет к `#RRGGBB`; не непрозрачный alpha отклоняется,
поскольку Excel cell style не даёт ему сохраняемую визуальную семантику. Style
color принимает `Color`, а `number_format` — непустую Excel format string без
разбора библиотекой.

**Conditional formatting**:
Правила условного форматирования открытого XLSX сохраняются без изменений, но
не имеют API чтения, создания или изменения в v1 и не влияют на `cell.style`.
Публичное управление такими правилами — приоритетная возможность после v1.

**Named Style**:
Именованный Style в неизменяемом registry редактируемого Workbook, передаваемом
в `Workbook.new` или `Workbook.open_edit`. Применяется через полную замену
style к Cell или Range. Он не сериализуется как Excel Cell Style и не
отслеживается ячейкой после применения; у ReadWorkbook и Template registry нет.
Неизвестное имя или отсутствие registry завершается `KeyError` до изменения.

**Style block**:
Ленивая прямоугольная операция `Range.set_style` или `Range.patch_style` в
OperationLog. Последовательность блоков сохраняет порядок вызовов и не
materialize отдельные ячейки до чтения конкретной ячейки, `commit()` или
сериализации. Тогда блоки сворачиваются в итоговые области; XLSX записывает
для них стили отдельных ячеек, поскольку собственного стиля Range не имеет.

**Clear**:
Полное удаление ячейки или содержимого Worksheet, включая применённые стили.
`Worksheet.clear()` очищает Worksheet, а `Worksheet.cell(address).clear()` —
одну ячейку. Очистка ячейки в merge-диапазоне сначала отменяет этот merge;
очистка Worksheet также удаляет его Tables, freeze panes и размеры.
`Range.clear()` при пересечении Excel Table может очищать только её body:
header, totals и границу Table он не пересекает.

**Blank**:
Пустое значение ячейки, которое сохраняет её style. В отличие от него, Clear
удаляет и значение, и style.

**Template**:
Неизменяемый снимок Workbook IR и TemplateIndex, создаваемый через
`Workbook.open_template(...)` или `Template.compile(workbook)`; каждый render
возвращает независимую Workbook.

**Excel Table**:
Нативная табличная область Excel с именем, диапазоном и метаданными. Она может
быть создана вместе с DataFrame или над уже заполненным диапазоном.

**Template context**:
Набор данных для рендеринга Template. Пропущенные ключи и некорректные
repeating rows являются ошибками; лишние ключи игнорируются. Общие значения
доступны только через `root`, а значение текущего элемента блока — через `item`.

**Repeating rows**:
Соседние строки Template, размножаемые по элементам коллекции при рендеринге.
Их границы задаются парой markers `{{#name}}` и `{{/name}}`; поля элемента
указываются явно, например `{{ item.name }}`. Такой block не пересекает merge
или Excel Table; Link копируется вместе с relationship.

**Pivot table**:
Интерактивная Excel-сводка, агрегирующая данные по полям и категориям. Ruxcel
сохраняет существующие Pivot tables при редактировании книги, помечая их для
refresh при следующем открытии Excel, но не создаёт их.

**Pivot source**:
Excel Table или cell range, из которых Pivot table получает данные. Структурные
изменения поддерживаются только для источника Excel Table; её переименование
обновляет зависимые Pivot caches, а удаление при наличии зависимости запрещено.
У такой Table нельзя менять range, headers, column formats или состав колонок.

**Sort state**:
OOXML-метаданные сортировки Excel Table. Ruxcel сохраняет прочитанный sortState
при редактировании существующей книги.

**In-memory I/O**:
Чтение Workbook из bytes и сохранение Workbook в bytes без временного файла.
