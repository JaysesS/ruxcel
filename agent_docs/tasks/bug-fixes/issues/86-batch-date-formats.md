# 86. Сохранять даты и форматы Workbook при пакетной записи

Type: task
Status: claimed
Blocked by: 28, 40, 43, 75, 84

## What to build

Применять существующие правила семантического формата в пакетных операциях. Не терять тип DATE или DATETIME при сохранении в открытую книгу. Учитывать приоритет существующего явного формата. Не менять согласованную семантику `Style`, `Table` и очереди. Нормализация времени отдельно в [84](84-dataframe-timestamp-timezone.md).

## Проблема и воспроизведение

На `15f43f1` через установленный Python API. Открыть пустую книгу через `open_edit_bytes`, на листе Report записать `dt = datetime(2026, 1, 1, 22)` через `write('A1', datetime=dt)`, `write_matrix('A2', [[dt]])` и `write_dataframe('A3', pyarrow.table({'ts': [dt]}))`. При повторном открытии A1 имеет тип DATETIME, а A2 и A4 получают NUMBER с `General`. Аналогичны date, write_row, write_column, fill_range и Range.fill. В новой книге при `WorkbookDefaults(datetime="dd-mm-yyyy hh:mm:ss", date="dd-mm-yyyy")` у этих путей применяется стандартный формат вместо заданного.

Аналогичная потеря типа при подстановке значений в шаблон. В строку
записать `{{ root.day }}` и `{{ root.when }}`. После
`Workbook.open_template_bytes(...).render({'day': date(2026,1,1), 'when': datetime(2026,1,1)})`
обе ячейки имеют правильный тип до сохранения, но повторное открытие даёт
NUMBER 46023. С жирным шрифтом без явного кода формата то же наблюдается
при `Template.compile` для новой книги.

## Ожидаемое поведение и Acceptance criteria

- [x] Воспроизвести на новой и открытой книге. Сверить date и datetime через scalar, matrix, row, column, заполнение диапазона и DataFrame. Проверить настройки Workbook и существующий приоритет явного формата, в том числе Table. Уточнить границы применения числового формата по действующему контракту. Не добавлять новых публичных настроек.
- [x] Проверить видимый результат на листе до и после чтения в другом порядке, commit, Template.compile, в ZIP/XML и в двух режимах чтения сохранённой книги. Покрыть полночь, эпохи, явные форматы, смешанные значения и сохранность остальных свойств стиля. Не превращать отложенные блоки в безусловную запись по каждой координате.
- [x] Проверить подстановку date и datetime в целую ячейку с обычным шрифтом и жирным без явного кода формата в обоих вариантах шаблона. Сохранить приоритет явного числового формата шаблона и тип текстовой интерполяции.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

2026-12-18. При проверке того же полного placeholder обнаружено ещё одно
расхождение с WorkbookDefaults. В новой книге с timezone Europe/Moscow
записать `2026-01-01 22:00` через `write(datetime=...)`, затем подставить
это же значение в целую соседнюю ячейку `{{ root.when }}` через
`Template.compile`. До и после сохранения в первом случае получается
2 января 01:00, а во втором 1 января 22:00. Воспроизведено с UTC и без
tzinfo. При применении настроек книги к типизированной записи в шаблоне
требуется сохранить и часовой пояс, и формат значения. Текстовая
интерполяция и правила для литералов Formula в этот сценарий не входят.

## Answer

На установленной сборке `445498a` все шесть пакетных путей оставляли
`General` у date и datetime. Writer новой книги подставлял стандартные
коды только при отсутствии Style. В открытой книге и в шаблоне с жирным
шрифтом повторное открытие давало NUMBER. Полные подстановки datetime
использовали UTC независимо от timezone книги.

При материализации WriteBlock сначала учитываются ранние пересекающиеся
Style, затем применяется формат даты или времени Workbook с сохранением
остальных полей. Явные `TableSpec.column_formats` при создании Table и
последующие изменения Style получают приоритет. Нестандартный `defaults.number`
применяется только к числу без прежнего Style, как у `write(number=...)`.
Обычный `General` у числа не требует создания Style. Операции остаются
отложенными до пересечения, снимка, commit или сохранения.

Для полных подстановок `root` и `item` учитываются часовой пояс и форматы
книги. Явные форматы шаблона сохраняются с учётом уточнения ниже.
При выходе datetime за допустимый диапазон ValueError указывает исходную
ячейку шаблона. Текстовая интерполяция и литералы Formula сохранили свои
правила.

Проверены обе системы дат, полночь, порядок чтения, стили до и после записи,
снимки Template, commit, ZIP/XML и открытие сохранённых bytes в read и edit.
На пересобранном установленном wheel CPython 3.14 прошли 20 новых проверок.
Смежная выборка вместе с ними дала 504 passed
(`python -m pytest -q tests/e2e/installed/workbook.py -k 'template or date or timestamp or workbook_defaults or semantic_format or repeated_number_write or overlapping or column_format or range_style or named_style or number_format or missing_scalar or batch_number_default or fill or dataframe'`).
Прошли `mypy --strict tests/e2e/installed/workbook.py`, `ruff-check`,
`cargo fmt --check` для затронутых crates и
`cargo clippy --locked --all-targets -- -D warnings`.

### Уточнение по ревью `0cd0a32`

На этой сборке подстановка даты заменяла формат исходного XF, если reader
показывал его как `General`. В XML проверено сохранение `numFmtId` 11, 20,
37, 46, 49 и 164 с пользовательским кодом `General`, включая флаги XF и
отдельное изменение шрифта. В частности, время без даты и длительность
после открытия остаются NUMBER. Правила распознавания форматов не менялись.

`Template.compile` учитывает явное присваивание `General` и сброс формата
через Style, в том числе через именованный стиль и patch. Признак явного
присваивания не влияет на сравнение стилей. Для книги без styles part
сохранение такого значения само по себе не создаёт styles part.
В обоих вариантах шаблона `General` из `TableSpec.column_formats`
учитывается только в теле соответствующего столбца. Прямой формат ячейки
сохраняет приоритет, ранее очищенные форматы Table не применяются заново.

Ограничение для сохранённого XLSX без такого столбца Table проверено
отдельно. Жирный шрифт с явным `General` и без кода формата получил один
и тот же XF с `numFmtId=0`. У `open_template_bytes` и при компиляции
повторно открытого файла уже нет признака, позволяющего различить эти два
случая. Тогда дата получает формат Workbook.

Для полных подстановок числа вне допустимой точности, бесконечности и
неподдерживаемого типа ошибка теперь содержит `Template.render`, лист и
адрес исходной ячейки. Типы исключений и правила литералов Formula сохранены.

На пересобранном установленном wheel прошли 23 дополнительные проверки.
Расширенная выборка вместе с ними дала 685 passed
(`python -m pytest -q tests/e2e/installed/workbook.py -k 'template or date or timestamp or workbook_defaults or semantic_format or repeated_number_write or overlapping or column_format or style or number_format or missing_scalar or batch_number_default or fill or dataframe or source_xf or builtin_serial_formats'`).
Прошли четыре теста `table_sort` в domain, `mypy --strict tests/e2e/installed/workbook.py`,
`ruff-check`, `cargo fmt --check` для корневого crate, domain и adapters,
`cargo clippy --locked --offline --all-targets -- -D warnings`.
