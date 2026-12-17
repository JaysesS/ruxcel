# 73. Проверять LoadLimits до материализации Workbook

Type: task
Status: claimed
Blocked by: none

## What to build

В обычном открытии Workbook через bytes и path проверить размер архива, объём распакованных частей, степень сжатия и фактическую глубину XML. Сохранить публичные сигнатуры, значения по умолчанию и защиту. Поведение streaming reader остаётся предметом [решения 48](../../excel-engine/issues/48-streaming-load-contract.md) и [задачи 49](../../excel-engine/issues/49-enforce-streaming-limits.md).

## Проблема и воспроизведение

На `c6a8c59` через установленный Python API. У небольшой книги с текстом в B2 переименовать `xl/sharedStrings.xml` в `xl/sharedStrings.XML` и обновить Target и Override. Добавить в `sst/extLst/ext` шестнадцать вложенных элементов своего пространства имён. При `max_xml_depth=16` обычные `open_read_bytes`, `open_edit_bytes` и `open_template_bytes` открывают изменённую книгу. При расширении `.xml` те же данные отклоняются с `OSError` и повтором имени операции. Кроме того, `LoadLimits(max_xml_depth=-1)` выдаёт `OverflowError`, а при открытии пути проверка размера вызывается после чтения всего файла. В `sst/extLst/ext/a` с двенадцатью дополнительными уровнями (глубина 16) дочерний `<c/>` не считается дополнительным уровнем, а `<c></c>` считается. Существующая fixture `_with_utf16_package_relationships` с комментарием `<!--Т-->` внутри `_rels/.rels` вызывает ложную ошибку XML и с LE, и с BE.

## Ожидаемое поведение и Acceptance criteria

- [ ] На безопасных малых fixtures проверить точный предел и превышение для read, edit и template из bytes и path. Проверять XML независимо от регистра расширения и учитывать глубину пустого тега наравне с явным закрытием. Не пропускать известные XML parts с нестандартными именами. Не пытаться разбирать как XML произвольные бинарные данные.
- [ ] Сохранить поддержанный сценарий неизменяемой `_rels/.rels` в UTF-16 с BOM. Разобрать глубину без искажения текста комментария, сверить LE и BE, сохранность part и защиту от dangling relationship. Не расширять контракт на редактирование произвольных кодировок.
- [ ] Не читать безусловно весь файл при превышении сжатого размера. Не полагаться только на объявленный размер. Проверить ошибку до материализации, в том числе тестом на уровне хранения. Превышение даёт OSError с именем операции без дублирования.
- [ ] Для всех четырёх параметров LoadLimits проверить ноль, отрицательные и слишком большие значения и неверный тип. Согласовать ValueError и TypeError с контекстом, stubs и docstrings.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке до исправления все шесть открытий дублировали имя
операции. Они пропускали глубину 17 при пределе 16 у пустого тега и у
`sharedStrings.XML`. В ZIP с объявленными 60 и фактическими 61 байтом при
6 сжатых байтах проходил предел 10:1. У обоих вариантов UTF-16 комментарий
`<!--Т-->` вызывал ложный отказ. У 28 неверных аргументов тип исключения
либо контекст расходился с контрактом.

Теперь при открытии пути storage читает до первого байта сверх лимита.
Отдельные проверки Rust подтвердили остановку на пятом байте при лимите 4,
работу с максимальным лимитом и приоритет отказа над декодированием.
Адаптер проверяет сумму распакованных байтов и фактический размер каждой
части относительно её сжатого размера. Глубина учитывает пустые элементы,
регистр расширения, XML из типов содержимого и цели известных связей.
Бинарная часть без XML-семантики остаётся непрочитанной XML-парсером.
Для исходной `_rels/.rels` с BOM декодируется только копия для проверки.
Проверены LE и BE, неизменность байтов после добавления листа и отказ при
dangling relationship. Имена операций добавляют bindings. Для `LoadLimits`
обновлены контекст ошибок и документация в extension и stub. Значения по
умолчанию и поведение `scan_batches` сохранены.

При повторной проверке `747f5bd` обнаружен обратный случай. Если в обоих
заголовках ZIP объявить сжатый размер 7 вместо 6, часть размером 61 байт
проходила при пределе 10:1. Теперь адаптер проверяет завершение DEFLATE,
фактически потреблённые и распакованные байты и CRC. Прямые зависимости
`flate2` и `crc32fast` используют уже зафиксированные версии. Проверены
обычные ZIP и архив с data descriptors.

Проверка глубины охватывает VML и известные внутренние связи Workbook и
Worksheet, включая sharedStrings с нестандартным путём и ошибочным бинарным MIME.
Способ чтения значений sharedStrings сохранён. Для произвольных частей явно
заданный бинарный Override имеет приоритет над Default и расширением, включая
`raw.XML`, `raw.RELS` и `raw.VML`. Дубликаты Default и Override с разным
регистром отклоняются. Отдельно проверены приоритеты и дубликаты типов styles.

Проверки после `bash target/ruxcel-rebuild.sh` на CPython 3.14

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'load_limit or depth_limit or utf16 or invalid_integer or batch_config_scans_last_row or table_rejects_invalid_relationship or styles_part or duplicate_default or duplicate_styles or dangling or package_relationships'` — 256 passed. Включены точные пределы и снижение каждого из четырёх пределов на единицу для read, edit и template из bytes и path.
- `cargo test --lib --locked --offline reads_text_cell` — 1 passed.
- `cargo test --manifest-path src/application/Cargo.toml --locked --offline workbook_service` — 4 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline` — 21 passed.
- Для корневого crate, application и adapters прошли `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings`. Прошли `ruff-check` для установленного e2e и stub, `mypy ruxcel.pyi` и `scripts/check_api_docstrings.py`.
