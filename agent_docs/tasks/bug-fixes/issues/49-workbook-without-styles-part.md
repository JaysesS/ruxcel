# 49. Открывать книги без необязательного styles part

Type: task
Status: resolved
Blocked by: none

## What to build

Читать книги без стилей с прямым стилем по умолчанию. При редактировании сохранять непротиворечивый пакет, включая добавление прямого стиля.

## Проблема и воспроизведение

На `6a878a8` через установленный Python API. Для листа Sales с числом 24 в B2 убрать необязательный `xl/styles.xml` вместе с relationship и Override. Все три `Workbook.open_*_bytes` сообщают `specified file not found in archive`. Потоковый reader читает 24.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить открытие read, edit и template и обычное сохранение без стилей.
- [x] Проверить добавление Style и согласованность XML, content types и relationships. Отсутствие части с объявленной, но недействительной связью не следует считать нормой.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке до исправления открытие Sales с числом 24 в B2 без
styles part завершалось `OSError`. Reader и патчер обращались к фиксированному
`xl/styles.xml`, а streaming пропускал любую ошибку чтения этой части.

Теперь reader, streaming и патчер используют путь из workbook relationship.
Без связи действует прямой Style по умолчанию. При сохранении удаляются старые
индексы стилей без определений. Обычная запись числа не создаёт styles part.
Для первого отличного от стандартного Style патчер добавляет XML, relationship
и Override, не заменяя несвязанную часть с занятым именем. Проверены повторное
сохранение, нестандартный путь, UTF-8 BOM и префиксы пространств имён. Битая,
внешняя, дублирующаяся связь и ссылка на Worksheet отклоняются.

Проверки после `bash target/ruxcel-rebuild.sh` на CPython 3.14:

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'styles_part'` — 10 passed.
- Тот же запуск с `-k 'style or worksheet_relationship or open_edit_add_worksheet or date_1904 or workbook_packages'` — 206 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline reads_style_parts_without_python` — 1 passed.
- Прошли cargo fmt для adapters, штатный ruff-check и `cargo clippy --locked --offline --all-targets -- -D warnings` в корне.
- При прямой проверке исключённого из mypy файла workbook.py остаются 29 прежних ошибок. При отдельном Clippy для adapters с `-D warnings` остаются три прежних замечания в read_tables и чтении Pivot.

### Минимальный styles part

На `0bbf2f4` добавление первого Style при пустом `styleSheet` или отсутствии
секций шрифтов, заливок и границ завершалось ошибкой `missing numFmts`
или `missing fonts`. Теперь патчер вставляет недостающие секции в порядке
OOXML и резервирует начальные записи для прямого Style по умолчанию.
Существующие атрибуты, исходный `xf` и `dxfs` сохраняются. Соседние ячейки
без стиля или со старым индексом вне исходного `cellXfs` остаются с General.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k minimal_styles_part` — 8 passed.
С выборкой `-k 'style or source_xf or worksheet_relationship or open_edit_add_worksheet or date_1904 or workbook_packages'` — 217 passed.
Также прошли Rust-тест `reads_style_parts_without_python`, cargo fmt для adapters,
корневой Clippy и штатный ruff-check. Диагностика mypy для workbook.py не изменилась.

### Проверки связей, типа содержимого и глубины XML

На `66cf149` открытие допускало связь с отсутствующим Type или пустым Id,
неверный MIME и оставшийся Override после удаления styles part. Переименование
styles part в `xl/styles.XML` или `xl/fmt.dat` позволяло обойти `max_xml_depth`.
Теперь все три режима открытия проверяют глубину XML по пути из связи.
Reader и streaming требуют непустые Type и Id у связей Workbook. Для styles part
они проверяют MIME из Override, а при его отсутствии — из Default по расширению.
Override для отсутствующей части стилей отклоняется. Существующая часть без
связи остаётся нетронутой.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k styles_part` — 33 passed.
С выборкой `-k 'styles_part or worksheet_relationship or worksheet_identity or open_edit_add_worksheet or depth_limit or load_limit or shared_strings or workbook_packages or content_type'` — 122 passed.
Прошли Rust-тест `reads_style_parts_without_python`, cargo fmt для adapters,
корневой Clippy и ruff-check. Диагностика mypy для workbook.py совпадает с исходной.

### Сохранность исходных стилей при добавлении первого Style

На `a6a3eba` новая ячейка получала чужую заливку или границу из записи 0.
При ссылке исходного `xf` на отсутствующий `numFmtId="164"` формат даты для B2
превращал число 13 в соседней C2 в дату. Воспроизведены и подмены шрифта,
заливки и границы, включая присвоение соседу `gray125`.

Патчер сохраняет исходные записи на своих местах. Для прямого стиля
по умолчанию в открытой книге он добавляет собственные компоненты при первом
использовании. Так в новый стиль не попадают свойства вне публичного Style,
например градиент. Ссылки из `cellXfs` и `cellStyleXfs` резервируют номера
форматов. При добавлении шрифтов, заливок и границ патчер заполняет стандартным
значением только те незанятые позиции со старыми ссылками, до которых дошла
запись. Перед расширением `cellXfs` проверяются индексы ячеек, строк и столбцов.
Существующие индексы, в том числе с пробелами, сохраняются.

При открытии отклоняются повторные Default для расширения styles part
без учёта регистра и относительный PartName в Override стилей.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k styles_part` — 45 passed.
С выборкой `-k 'style or source_xf or worksheet_relationship or open_edit_add_worksheet or date_1904 or workbook_packages or content_type or number_format or font or direct_alignment'` — 262 passed.
Прошли Rust-тест `reads_style_parts_without_python`, cargo fmt для adapters,
корневой Clippy и штатный ruff-check. Диагностика mypy для workbook.py совпадает
с исходной.

### Потоковое чтение и тип содержимого будущей части стилей

На `2197b71` при `s=" 0 "` и `numFmtId="14"` обычное чтение возвращало дату,
а `scan_batches` — число. Теперь оба режима учитывают пробелы вокруг индекса
и возвращают 13 января 1900 года для исходного значения 13.

Книга без связи со стилями и с двумя Default для `xml` и `XML` открывалась,
но после записи первого Style результат уже не открывался. Теперь при открытии
проверяются дубли Default для расширения будущей части стилей. Наличие самой
части для этого не требуется.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k styles_part` — 47 passed.
С выборкой `-k 'styles_part or content_type or scan_batches or number_formats'` — 76 passed.
Прошли Rust-тест `reads_style_parts_without_python`, cargo fmt для adapters,
корневой Clippy и штатный ruff-check. Диагностика mypy для workbook.py совпадает с исходной.
