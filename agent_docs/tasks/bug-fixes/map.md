# Исправления ошибок Ruxcel — карта задач

Нормативный контекст: [spec](spec.md), [глоссарий](../../CONTEXT.md),
[сводка первого релиза](../release-readiness.md). Сверка 2026-12-18.

Статус и Blocked by в issue — источник истины. needs-info означает
зависимость от записанного ответа; ready-for-agent допускает технические
зависимости, поэтому перед работой нужно проверить их завершение.

## Проверки типов и линтеры

- [122. Чистая сборка API](issues/122-clean-api-build.md) — resolved. [Проверка](issues/122-clean-api-build.md#answer).

- [113. Сигнатуры Python API](issues/113-python-signatures.md) — resolved. [Сверка установленного API](issues/113-python-signatures.md#answer).
- [114. Замер памяти последнего блока](issues/114-partial-chunk-metric.md) — resolved. [Регрессия на 1001 строке](issues/114-partial-chunk-metric.md#answer).
- [115. Проверять числа в исходной закреплённой панели](issues/115-frozen-pane-input.md) — resolved. [Проверка обеих осей](issues/115-frozen-pane-input.md#answer).
- [116. Проверять внутренние crates и весь Python-код из hooks](issues/116-lint-coverage.md) — resolved. [Проверка маршрутизации и отказов](issues/116-lint-coverage.md#answer).
- [117. Ограничить анализ собственными исходниками](issues/117-analysis-scope.md) — resolved. [Проверка состава файлов](issues/117-analysis-scope.md#answer).
- [118. Уточнить проверки исключений в тестах](issues/118-test-exceptions.md) — resolved. [Проверенные отказы](issues/118-test-exceptions.md#answer).
- [119. Проверять разбиение строк в O20](issues/119-o20-chunk-coverage.md) — resolved. [Разбиение без потерянных строк](issues/119-o20-chunk-coverage.md#answer).
- [120. Исключить исследовательские материалы из sdist](issues/120-sdist-handoff.md) — resolved. [Состав двух архивов](issues/120-sdist-handoff.md#answer).
- [121. Согласовать импорт xml_digest в новых скриптах O20](issues/121-o20-xml-import.md) — resolved. [Проверка импорта](issues/121-o20-xml-import.md#answer).

## Аудит 2026-12-17

Случаи 27–38 проверены через установленный API. Результаты и команды приведены
в Answer каждой задачи. Перед [приёмкой кода](../excel-engine/issues/50-code-acceptance.md)
проверены таблицы, исходные значения, переполнение ZIP и пропуск ячеек.
Результаты для Windows 11 ещё предстоит сверить в [E46](../excel-engine/issues/46-desktop-excel-acceptance.md).

- [27. После удаления Excel Table ссылка может указывать на соседнюю таблицу](issues/27-stable-excel-table-handles.md) — resolved. Ссылки проверены после удаления и переименования, отдельная проверка стиля в 1205c79 (`500ba41`).
- [28. Чтение меняет результат пересекающихся fill и Style](issues/28-overlapping-block-read-order.md) — resolved. Порядок записей и наследование Style проверены до и после сохранения (`2d2ba16`).
- [29. Template.compile теряет отложенные batch-записи и стили](issues/29-template-pending-writes.md) — resolved. Проверены снимок отложенных значений и Style, вставки после render с commit и без него (`571df45`).
- [30. insert_rows меняет имена столбцов и отвергает внутренние ссылки](issues/30-insert-row-reference-tokens.md) — resolved. Проверены A1, границы листа, структурированные ссылки и совпадения с именами Table (`320e332`).
- [31. Сохранить межлистовые ссылки после вставки в открытой книге](issues/31-open-edit-insert-dependent-sheets.md) — resolved. Вставка обновляет зависимые листы и группы Formula, повторная проверка проведена после 56 (`6c94101`).
- [32. Template пропускает ссылки на диапазон повторяемых строк](issues/32-template-formula-range-intersection.md) — resolved. Проверены диапазоны и подстановки Formula при повторном render и точном выборе листа (`2b6d021`).
- [33. Новый Worksheet в открытой Workbook не попадает в XLSX](issues/33-open-edit-add-worksheet.md) — resolved. Новые листы, parts, связи и content types проверены при повторном сохранении, включая коллизии имён и ID (`63381c2`).
- [34. save и to_bytes возвращают RuntimeError вместо ошибок контракта](issues/34-save-exceptions.md) — resolved. Проверены типы ошибок, контекст, длина значений, сохранность прежнего файла и очистка временного файла (`141f6fc`).
- [35. Неуспешная запись Excel Table оставляет часть данных](issues/35-atomic-table-write.md) — resolved. Границы, сдвиг соседней Table, итоги и ключи сортировки проверяются до записи (`fda84dc`).
- [36. Потоковое чтение теряет пустой строковый cache Formula](issues/36-stream-empty-formula-cache.md) — resolved. Проверены пять состояний cache при обычном и потоковом чтении, shared Formula и оба режима metadata (`0d9790f`).
- [37. Range.clear обходит и запоминает даже пустые координаты](issues/37-sparse-range-clear.md) — resolved. Разреженная очистка и границы Table проверены с группами Formula и Link, вставкой строк, объединением и переносом XML в Template (`ed8bd07`).
- [38. Сохранить прямой Style при вставке строк в открытой книге](issues/38-insert-source-style.md) — resolved. После 44 и 50 проверены обе стороны наследования, сохранность высот и повторные вставки у границы листа (`ecb664a`).

## Приёмка 2026-12-18

- [108. Отказ при переполнении классического ZIP](issues/108-classic-zip-output.md) — resolved. [Проверены](issues/108-classic-zip-output.md#answer) каталог, прежний файл и повторное сохранение.
- [109. Значения до start_row в потоке](issues/109-scan-values-before-start-row.md) — resolved. [Проверены](issues/109-scan-values-before-start-row.md#answer) пропуск индексов, shared anchors и глубина XML.
- [110. Неполный datetime и остановка W1](issues/110-w1-validation.md) — resolved.
- [111. Устаревшая формула после сортировки](issues/111-template-overwritten-sorted-formula.md) — resolved.
- [112. Прерывание чтения между блоками DEFLATE](issues/112-deflate-interrupted-read.md) — resolved.

## Регрессии исходной сборки 9195508

- [39. Сохранить Style и totals Excel Table в новом XLSX](issues/39-table-spec-serialization.md) — resolved. Все стили и итоги новой книги проверены с учётом исправлений заголовков в 51 (`efc87d8`).
- [40. Сохранить полный прямой Style и оформление пустых ячеек](issues/40-full-style-serialization.md) — resolved. Подтверждена сериализация полного Style, включая Blank, форматы и оформление после очистки и merge (`6cb74cc`).
- [41. Сохранить тип и отсутствие cache Formula при записи](issues/41-formula-cache-writer.md) — resolved. В XML новой и редактируемой книги сохранены типы и отсутствие cache, в том числе у SUBTOTAL (`389ad9a`).
- [42. Отличать пустой текст от Blank после сохранения](issues/42-empty-text-round-trip.md) — resolved. Проверены пустой текст, Blank, подпись Link, сохранность Style и результаты Template в обоих режимах записи (`183a0dd`).
- [43. Сохранить тип DATETIME для полуночи с форматом даты и времени](issues/43-midnight-datetime.md) — resolved. Проверены полночь, обе эпохи, выбор секции для нуля и сохранность времени после сортировки (`77eb551`).
- [44. Записать данные в пустой лист открытой Workbook](issues/44-self-closing-sheet-data.md) — resolved. Проверены первая запись, очистка и перезапись, сохранность соседних ссылок и атрибутов строк и колонок (`832c983`).
- [45. Защитить источник Pivot после переименования Table](issues/45-pivot-source-after-rename.md) — resolved. Проверены переименование, защита источников, очистка независимых и общих кешей, парные теги и внешние связи (`2459dd4`).
- [46. Разрешать абсолютные пути Worksheet в relationships](issues/46-absolute-package-targets.md) — resolved. Оба reader и patch используют проверенные пути листов, проверены идентификаторы, глубина XML и система дат (`dd51496`).
- [47. Записать формулы итогов Table в открытой Workbook](issues/47-edited-table-totals.md) — resolved. Проверены пять функций, синхронизация итогов и фильтра, сохранность Formula и cache, повторное редактирование XML с BOM (`bf5d260`).
- [48. Записывать freeze panes внутри sheetView и сохранять исходную панель](issues/48-edited-freeze-panes.md) — resolved. В первичном окне сохраняются параметры панели, явная замена и снятие проверены через XML двух сохранений (`1269513`).
- [49. Открывать книги без необязательного styles part](issues/49-workbook-without-styles-part.md) — resolved. Проверены необязательный и минимальный styles part, согласованность связей и типов, глубина XML, стили соседей и потоковое чтение (`31d9cfb`).
- [50. Сохранить изменённый Style при повторе строк открытой книги](issues/50-repeating-style-precedence.md) — resolved. Проверены перенос Style и очистка исходных позиций, после 40 подтверждены шрифт и формат (`8e17ab3`).

## Дополнительные сценарии из ревью создания Table

- [51. Проверять уникальность заголовков Excel Table до записи](issues/51-table-header-uniqueness.md) — resolved. Проверены ширина, непустые имена и уникальность заголовков с учётом регистра Unicode (`fb4b6ec`).
- [52. Требовать commit перед сдвигом данных через add_table](issues/52-add-table-commit.md) — resolved. Вставка заголовка и сортировка требуют commit при отложенных записях, включая записи на других листах. Проверены отказы до и после сериализации (`d81bd82`).
- [53. Согласовать сохранение Excel Table без строк данных](issues/53-table-without-body.md) — resolved. [Проверки](issues/53-table-without-body.md#answer). Создание и сужение требуют строки данных. Сохранены исходные пустые Table, итоги и Pivot.
- [54. Проверять строку итогов до применения ExcelTable.apply_spec](issues/54-apply-spec-totals-bounds.md) — resolved. Проверены границы и занятость итогов, сохранность данных, ссылки на диапазоны, array и spill (`339fa03`).

## Текст и shared Formula в SpreadsheetML

- [55. Сохранить возврат каретки и буквальные коды Excel в тексте](issues/55-spreadsheet-text-escapes.md) — resolved. Проверены однократное преобразование текста, сохранность выражений и итогов, экранирование Template и XML (`ad6f3ff`).
- [56. Сохранить функции и имена при раскрытии shared Formula](issues/56-shared-formula-relative-references.md) — resolved. Проверено раскрытие ссылок и сохранность shared Formula, включая посторонние элементы с именем sheet после 46 (`0505895`).

## Границы больших диапазонов

- [57. Проверить границы материализации диапазонов Style при commit и сохранении](issues/57-range-style-materialization.md) — resolved. [L4 согласован](issues/57-range-style-materialization.md#comments). До подтверждения совместимости ZIP64 при доказанном превышении границ классического ZIP требуется атомарная `OSError`.

## Высота строк и числовые границы Worksheet

- [58. Переносить высоту пустой строки при повторе строк Template](issues/58-repeating-row-heights.md) — resolved. Проверены перенос высот и оформления, 15 пунктов, вставки до и после повтора, отказы на границе листа (`3c077d7`).
- [59. Согласовать ошибки числовых границ Worksheet и BatchConfig](issues/59-worksheet-integer-input-errors.md) — resolved. Проверены числовые границы, имена столбцов, неизменность данных при отказе и изоляция проверки типов каждой строки (`257774d`).

## Защита заголовков и итогов Excel Table

- [60. Исключить потерю значения при записи поверх заголовков и итогов Table](issues/60-protect-table-headers-totals.md) — resolved. Проверены атомарный отказ записи поверх заголовков и итогов, перенос и сортировка, сохранность данных при отсутствии строки заголовков (`5369b1c`).

## Сохранение атрибутов исходного оформления

- [61. Сохранять не редактируемые через Style атрибуты исходного xf](issues/61-preserve-source-xf-attributes.md) — resolved. Проверены частичные правки, исходные xf, цвета темы и пользовательской палитры, сохранность соседнего оформления (`d402e04`).

## Пропущенные скалярные значения

- [62. Записывать пропущенные скалярные значения как Blank](issues/62-nullable-semantic-values.md) — resolved. Проверены все aliases, сохранность оформления, явный Blank, отсутствие pandas и контекст числовых ошибок в batch (`dc554e1`).

## Внешние ссылки

- [63. Читать полный URL с фрагментом и подпись Link](issues/63-hyperlink-fragment-and-label.md) — resolved. Проверены URL и подписи, разреженные ссылки и префиксы, оставшиеся ошибки обычного чтения sharedStrings выделены отдельно (`2ebccdb`).

## Форматы столбцов Table

- [64. Сохранять column_formats отдельно от прямого Style ячейки](issues/64-preserve-table-column-formats.md) — resolved. Оформление столбцов Table и прямой Style проверены раздельно, сохранены общие DXF, стили при сортировке и свойства соседних столбцов (`39f0868`).

## Общие строки XLSX

- [65. Исключить panic и потерю текста при чтении sharedStrings](issues/65-shared-strings-reader.md) — resolved. Проверены общие строки, индексы, совпадение проверяемых частей ZIP и сохранность оригинала при редактировании (`3da5eda`).

## Границы листа при вставке и чтении

- [66. Проверять границу закрепления до вставки строк](issues/66-insert-rows-pane-bounds.md) — resolved. Сдвиг панели при вставке строк и заголовка Table проверен на последней допустимой строке и за её границей (`3d9a704`).
- [67. Исключить аварийное завершение при чтении разреженного Worksheet](issues/67-sparse-worksheet-open.md) — resolved. Чтение разреженных значений и формул проверено с ограничением адресного пространства и контролем импортированной сборки (`ee5dc1c`).

## Подстановка и проверка scalar

- [68. Учитывать пропущенные scalar при подстановке Template](issues/68-template-missing-values.md) — resolved. Проверены пропуски и однократная подстановка исходного текста и Formula, сценарии экранирования собраны в 55 (`62670c3`).
- [69. Согласовать ошибки числовых scalar и контекст отказа](issues/69-scalar-numeric-errors.md) — resolved. Проверены числовые типы, точность Decimal, контекст ошибок scalar и DataFrame и сохранность данных при отказе (`1e81b0f`).

## Внутренние ссылки

- [70. Сохранять внутренние Link при создании Workbook](issues/70-internal-link-writer.md) — resolved. Проверены внутренние ссылки, подписи, исходные адреса и контекст отказа до изменения файла (`1ed690d`).

## Чтение XML листа

- [107. Сохранить смысл исходных логических значений XLSX](issues/107-source-boolean-values.md) — resolved. [Проверки](issues/107-source-boolean-values.md#answer). Проверены флаги, Blank, кеш Formula и диагностика ошибок в Workbook и потоке.
- [106. Сохранить текст исходной ячейки t="str" без формулы](issues/106-source-str-without-formula.md) — resolved. [Проверки](issues/106-source-str-without-formula.md#answer). Различаются пустой текст, отсутствующее значение и исходный текст с ведущими нулями.
- [71. Читать CDATA в выражениях Formula и значениях ячеек](issues/71-worksheet-cdata-values.md) — resolved. Проверены выражения и значения в CDATA, повторные сохранения с merge, Table и Pivot (`d432e78`).
- [72. Удалять связи Table независимо от записи XML-атрибутов](issues/72-deleted-table-relationships.md) — resolved. Сверены связи, content types, повторное открытие и добавление новой таблицы после удаления (`bf79394`).

## Границы открытия и автоматическая приёмка 2026-12-18

- [73. Проверять LoadLimits до материализации Workbook](issues/73-workbook-open-load-limits.md) — resolved. Проверены размер, степень сжатия, глубина XML по типам и связям и ошибки для read, edit и template из path и bytes. Контракт потока остаётся в Engine 48 (`cac84fd`).
- [74. Завершать итерацию BatchScanner сразу после close](issues/74-closed-batch-scanner.md) — resolved. Проверены исчерпание очереди и сохранность выданных строк после закрытия, поздняя ошибка остаётся видна открытому потоку (`947618e`).
- [75. Поддержать Formula и её cache при заполнении диапазона](issues/75-fill-formula-cache.md) — resolved. Оба метода заполнения сохраняют выражение и cache. Проверены пересечения, защищённые ячейки и связи XLSX (`cbd1119`).
- [76. Указывать операцию и координаты в ошибках адресов и размеров](issues/76-worksheet-address-error-context.md) — resolved. Подтверждена диагностика 12 методов, проверены таблицы и сохранность отложенных значений в обоих режимах (`01a0902`).
- [77. Запрашивать пересчёт формул после edit и render](issues/77-edited-formula-recalculation.md) — resolved. Проверены запрос пересчёта с сохранением cache и остальных свойств, отсутствие изменений при открытии и сохранении, порядок и пространства имён (`1324a7c`).
- [78. Предупреждать о неподдерживаемых частях при каждом способе открытия](issues/78-workbook-open-warnings.md) — resolved. Подтверждены отдельные и совместные предупреждения для chart и drawing в шести вариантах открытия и отключение через OpenOptions (`e186620`).
- [79. Проверять длину выражения Formula до изменения книги](issues/79-formula-length-before-mutation.md) — resolved. Подтверждена проверка введённой и сохраняемой длины до изменения, включая префиксы функций, сдвиги и итоги Table. Исходные формулы сохраняются (`b9f0a84`).
- [80. Проверять имена новых таблиц и переименования до изменения Workbook](issues/80-table-name-validation.md) — resolved. Подтверждена проверка новых имён и автоподбор при коллизиях до и после commit, включая неизменность старых имён (`ca4dd3e`).
- [81. Сохранять завершающую фигурную скобку в выражении Formula](issues/81-formula-trailing-brace.md) — resolved. Проверены оба края формулы, шаблоны, cache и границы длины с префиксами функций (`482c0e5`).
- [82. Разрешать выходной лист Pivot по фактической связи](issues/82-pivot-output-relationships.md) — resolved. Проверены защита источника и вывода, общие кэши, сохранность сторонних связей и очистка при разных именах частей (`15f43f1`).
- [83. Учитывать числовые ссылки XML в пространстве имён атрибута связи](issues/83-relationship-attribute-namespace.md) — resolved. Подтверждена равнозначность URI для связей Workbook, Link, Table и Pivot (`1322c5b`).
- [84. Учитывать часовой пояс Workbook для timestamp из DataFrame](issues/84-dataframe-timestamp-timezone.md) — resolved. Проверены единицы времени, исходный пояс, UTC и зона Workbook, типизированные столбцы и сохранность данных при выходе за пределы календаря (`c64f026`).
- [85. Предупреждать при открытии книги с внешними подключениями](issues/85-external-connections-warning.md) — resolved. Проверены предупреждения и сохранность подключений при разных путях и регистре букв (`b4139d5`).
- [86. Сохранять даты и форматы Workbook при пакетной записи](issues/86-batch-date-formats.md) — resolved. Проверены типы дат в пакетных записях и шаблонах, включая очистку ячейки, изменение шрифта и снятие формата Table (`3b24266`).
- [87. Обновлять границы данных открытого листа при сохранении](issues/87-edited-sheet-dimension.md) — resolved. Проверены границы изменённых листов, исходные пространства имён, повторное чтение и видимость последних строк в независимом reader (`c64e02f`).
- [88. Сохранять позицию пустой оформленной ячейки без явного адреса](issues/88-implicit-blank-style.md) — resolved. Проверены позиции и стили пустых ячеек без адреса при чтении, очистке, изменении соседей, вставке и подстановке шаблона (`be98c36`).

## Итоговая проверка 2026-12-18

- [89. Сохранять группы Formula при вставке заголовков Table](issues/89-table-insert-formula-groups.md) — resolved. Сохранены XML и защита массива при явной вставке и добавлении заголовков независимо от чтения Formula (`eeeef49`).
- [90. Проверять группы Formula при объединении ячеек](issues/90-merge-formula-groups.md) — resolved. Сохранены оставшиеся shared Formula, проверены недопустимые пересечения array и spill и защита после повторного открытия (`851b823`).
- [91. Согласовать диапазон Table после повторения строк выше неё](issues/91-template-table-range.md) — resolved. Таблица и имеющийся фильтр следуют за повторениями строк. Проверены итоги, сохранность настроек, XML и повторное открытие (`b341aea`).
- [92. Не изменять заголовки и итоги Table через подстановку](issues/92-template-table-protected-rows.md) — resolved. Подстановки в заголовок и итоги отклоняются с адресом исходной ячейки, проверены допустимые замены в теле и рядом с Table (`1ca5e9b`).
- [93. Учитывать диапазоны гиперссылок при сортировке и удалении Table](issues/93-table-grouped-hyperlinks.md) — resolved. Проверены перенос ссылок при сортировке, пересечение с границей таблицы, ключи сортировки и удаление (`0909d87`).
- [94. Учитывать группы Formula при изменении и удалении Table](issues/94-table-formula-groups.md) — resolved. Проверены сортировка, удаление Table, замена итогов, сохранность соседних формул и атомарность отказов (`f7a0217`).
- [95. Отклонять недопустимые в XML символы внешних ссылок](issues/95-external-link-xml.md) — resolved. Проверены допустимые URL, отказ до изменения при запрещённых в XML символах адреса или фрагмента и сохранность ячеек (`3014a47`).
- [96. Сохранять внутреннюю ссылку без решётки при копировании](issues/96-internal-link-origin.md) — resolved. При повторе строк и сортировке сохраняются исходное назначение, URL и подпись независимо от наличия решётки (`5a49100`).
- [97. Сохранять нетронутые группы Formula над повторяемым блоком](issues/97-template-formula-groups.md) — resolved. Проверены сохранение групп над блоком, правки на том же листе и защита пустых позиций при повторе строк (`8387dd8`).
- [98. Сохранить границы источника и вывода Pivot при сдвиге строк](issues/98-pivot-structural-ranges.md) — resolved. Проверены защита диапазона источника, сдвиг вывода и повторная вставка в исходной и открытой книге (`978ce5c`).
- [99. Переносить диапазоны исходного sortState при сдвиге Table](issues/99-table-sort-state-shift.md) — resolved. Проверены прямые и вложенные параметры сортировки, повторное сохранение и перенос в обе стороны (`af2a9f5`).
- [100. Не переназначать оборванные гиперссылки при записи соседней ячейки](issues/100-hyperlink-relationship-target.md) — resolved. Проверены отказ при оборванной связи, совместные идентификаторы, внутренняя ссылка и оба режима потока (`83760c1`).
- [101. Принимать заявленные числовые форматы native memoryview](issues/101-native-memoryview-formats.md) — resolved. Проверены числовые ctypes, нативные n и N, пустые измерения, снимок и атомарный отказ (`5189bad`).
- [102. Принимать Mapping согласно аннотациям Python API](issues/102-python-mapping-inputs.md) — resolved. Проверены MappingProxyType, UserDict, независимость снимков, вложенные пути и корректные ошибки API (`1454880`).
- [103. Проверять тип кеша при создании Formula](issues/103-formula-cache-types.md) — resolved. Проверены допустимые типы кеша, подклассы, диагностика Formula и независимость числовой записи (`db0ef24`).
- [104. Сохранять закодированные символы в адресе внешней гиперссылки](issues/104-external-link-encoded-target.md) — resolved. Проверены все 256 октетов в двух регистрах, XML, соседние адреса и два сохранения (`4db4a48`).
- [105. Не терять исходные значения XML без представления в Workbook при изменении Table](issues/105-table-source-xml-values.md) — resolved. Проверены защита дат при изменении Table и подстановке, переименование, очистка spill и соседние ссылки (`cfb7bf1`).

## Решены

- [01: Direct Style не сериализуется при write](issues/01-direct-style-not-serialized.md) — resolved; direct number_format, bold и color пишутся в new и best-effort edit XLSX.
- [02: Best-effort edit не записывает новые ячейки и типы](issues/02-open-edit-write-cells-and-types.md) — resolved; patcher добавляет отсутствующие ячейки для всех публичных типов и hyperlink relationships.
- [03: Clear с последующей записью теряет данные при best-effort edit](issues/03-open-edit-clear-then-write.md) — resolved; clear удаляет OOXML data/layout/Table parts и сохраняет последующие writes.
- [04: Reset number format сбрасывает font](issues/04-number-format-reset-keeps-font.md) — resolved; reset number_format сохраняет font.
- [05: Merge открытой книги не очищает внутренние XML-ячейки](issues/05-open-edit-merge-clears-interior-cells.md) — resolved; merge очищает sparse interior XML cells и hyperlinks.
- [06: Range.fill допускает неограниченную промежуточную аллокацию](issues/06-range-fill-resource-limits.md) — resolved; limit проверяется до аллокации, scalar пишется без промежуточной матрицы.
- [07: Округление Excel serial datetime создаёт 24-й час](issues/07-datetime-serial-rounding-carry.md) — resolved; reader и streaming округляют до микросекунд и переносят сутки.
- [08: Строковый OOXML-патчер зависит от представления XML](issues/08-ooxml-patcher-accepts-valid-xml.md) — resolved; cell patch не зависит от порядка атрибутов и сохраняет значимые пробелы.
- [09: Layout patch не создаёт пустую строку и не валидирует panes](issues/09-layout-patch-and-freeze-validation.md) — resolved; пустая строка layout добавляется в `sheetData`, panes валидируются до save.
- [10: ReadWorkbook позволяет mutation](issues/10-read-workbook-allows-mutation.md) — resolved; mutation через read-only книгу завершается `TypeError` до изменения состояния.
- [11: Cell formula не предоставляет cached value](issues/11-cell-formula-cache-accessors.md) — resolved; Formula возвращает expression и различает отсутствующий и пустой cache.
- [12: OOXML reader привязан к `sheetN.xml`](issues/12-ooxml-reader-resolves-worksheet-part-by-name.md) — resolved; reader и patcher используют URI part из workbook relationship.
- [13: open_edit не сериализует вставку строк](issues/13-open-edit-insert-rows.md) — resolved; patcher сдвигает OOXML rows, cells, formulas, hyperlinks и Table refs.
- [14: open_edit не создаёт parts для новой Excel Table](issues/14-open-edit-does-not-create-excel-table-parts.md) — resolved; новые и изменённые Table синхронизируют OOXML parts и relationships.
- [15: Pivot range source и package consistency не валидируются](issues/15-pivot-range-source-and-package-validation.md) — resolved; reader валидирует cache/output parts, structural edits защищают range/output, а clear удаляет неиспользуемый cache.
- [16: Template.render теряет origin открытого XLSX](issues/16-template-render-loses-opened-package-origin.md) — resolved; opened Template передаёт origin и scalar patches в OOXML patcher.
- [17: Лимит materialized-ячеек для Range.fill](issues/17-range-fill-limit.md) — resolved; предел 1_000_000 ячеек.
- [19: Публичные stubs расходятся с runtime](issues/19-complete-installed-type-contract.md) — resolved.
- [20: Unit-тесты не собираются после расширения WorkbookState](issues/20-workbook-state-test-initializers.md) — resolved.
- [18: Workbook reader теряет систему дат 1904](issues/18-workbook-date-system-1904.md) — resolved; reader, edit-patcher и streaming используют исходную date system.
- [21: Reader создаёт некорректный datetime для serial вне диапазона Python](issues/21-serial-outside-python-date-range.md) — resolved; serial вне диапазона Python остаётся NUMBER в reader и streaming.
- [22: scan_batches не возвращает строки корректного XLSX](issues/22-scan-batches-returns-no-rows.md) — resolved; scanner использует 0-based границы `BatchConfig` ровно один раз.

Полный Style/API scope остаётся в Excel Engine; bug-задачи исправляют
подтверждённые нарушения уже существующих путей без повторного выбора scope.

## Новые ошибки ревью 2026-10-10

- [23: scan_batches теряет anchor shared formula вне выбранных колонок](issues/23-scan-shared-formula-outside-selected-columns.md) — resolved; исправлено и проверено через публичный API.
- [24: Shared formula с UTF-8 вызывает panic](issues/24-shared-formula-utf8.md) — resolved; исправлено и проверено через публичный API.
- [25: Сортировка открытой Excel Table оставляет direct styles на старых строках](issues/25-opened-table-sort-keeps-direct-styles.md) — resolved; исправлено и проверено через публичный API.
- [26: Параллельные save одного пути используют общий временный файл](issues/26-concurrent-save-temp-file.md) — resolved; уникальные временные файлы и конкурентная запись проверены Rust-тестами.
