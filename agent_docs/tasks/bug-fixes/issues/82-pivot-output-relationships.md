# 82. Разрешать выходной лист Pivot по фактической связи

Type: task
Status: resolved
Blocked by: 15, 45, 72

## What to build

Разрешать Pivot по отношениям выходного Worksheet с определением Pivot и проверенному cache. Учитывать внутреннюю связь с типом pivotTable, включая книги без дополнительной разметки листа. Если `pivotTableParts` явно присутствует, сохранить проверку указанных идентификаторов. Согласовать чтение и удаление. См. [B15](15-pivot-range-source-and-package-validation.md) и [подготовку E46](../../excel-engine/issues/46-desktop-excel-acceptance.md).

## Проблема и воспроизведение

На `39f0868` через установленный Python API. В `_sales_pivot_package()` изменить `Id="rId1"` на `Id='rId1'` в `xl/worksheets/_rels/sheet2.xml.rels` без изменения значения. Проверка связей проходит, но `open_edit_bytes` выдаёт `invalid Pivot package: output relationship`. При наличии корректной связи с `pivotTableDefinition`, её cache и content types, но без дополнительного `pivotTableParts` в XML листа, получаем `missing output`. Контрольный исходник открывается, защищает источник и очищает лист Pivot.

## Ожидаемое поведение и Acceptance criteria

- [x] Сверить равнозначные формы XML, связь без дополнительного элемента на листе и уже поддержанные пакеты. Не принимать внешнюю связь, отсутствующий target, неверный тип содержимого или оборванное объявление за нужный Pivot.
- [x] Проверить защиту источника и выходной области, сохранение исходной привязки и refresh, разрешённую очистку выходного листа, повторное открытие и отсутствие висячих связей. Общий cache сохранять при наличии второго потребителя. Не добавлять API создания Pivot.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `429f2c3` воспроизведены обе ошибки открытия. Если
второй лист с общим cache не содержал `pivotTableParts`, очистка первого
удаляла нужный второму cache. Независимая проверка ZIP обнаружила оборванную
связь. При очистке удалялась и посторонняя связь с суффиксом `/pivotTable`.

Reader разрешает выходные листы по внутренним связям `pivotTable`, проверяет
явные объявления листа, пути, типы содержимого и привязку к cache Workbook.
Если у определения Pivot есть собственный файл связей, его cache должен
совпадать с указанным через `cacheId`. При отсутствии файла сохранён разбор
через `cacheId`. Патчер распознаёт типы связей Pivot по тому же URI.
Создание Pivot в публичный API не добавлено.

Проверки после `bash target/ruxcel-rebuild.sh` на CPython 3.14.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or recalculation or relationship or content_type or worksheet_target or table_part'` — 166 passed, в том числе 61 по `-k pivot`. Проверены защита, refresh, сохранение привязок, повторное открытие, очистка и независимая сверка ZIP/XML.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline pivot` — 1 passed.
- `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings` прошли для корневого crate и `src/adapters/Cargo.toml`. Прошёл `pre-commit run ruff-check --files tests/e2e/installed/workbook.py`.
- При прямом запуске mypy на исключённом из общей проверки `tests/e2e/installed/workbook.py` получены 34 ошибки за пределами изменённых строк. Проверка в desktop Excel относится к E46 и здесь не выполнялась.

### После ревью

На `482c0e5` воспроизведена потеря общих `pivotCacheRecords` при очистке
любого из двух листов с разными cache. Патчер сохраняет records, пока они
нужны хотя бы одному cache, и удаляет их с последним потребителем.
Сторонние внутренние связи сохраняются. Если после очистки такая связь
по-прежнему указывает на удаляемую часть Pivot, сериализация завершается
`OSError` до выдачи XLSX. Это проверено для определения Pivot, cache и records.

При открытии отклоняются разные `cacheId` одного определения cache и несколько
выходных листов одного определения Pivot. Общий `cacheId` у разных Pivot
сохраняется. Явный `r:id` определения cache проверяется по связи с records.
Также проверены дубли атрибутов, лишний корень XML, незакрытые определения,
второй блок `pivotCaches`, приоритет `Override` над `Default` и сравнение
MIME без учёта регистра.

После пересборки `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or recalculation or relationship or content_type or worksheet_target or table_part or excel_table_delete'` — 199 passed, отдельно `-k pivot` — 82 passed. Примеры `bash target/recheck-b82.sh` дали ожидаемые результаты. Повторно прошли Rust-тест Pivot, fmt, clippy и Ruff из списка выше. У mypy те же 34 ошибки вне изменённых строк.

### Повторная проверка

На `1322c5b` при двух `location` можно было вставить строку внутри вывода,
а при двух `worksheetSource` удалить исходную Table. Теперь reader отклоняет
неоднозначные `location`, `cacheSource` и `worksheetSource`. Для определений
Pivot и их связей он проверяет первый корневой элемент, сохраняя комментарии
и инструкции обработки XML. Дубли атрибутов проверяются по URI пространства
имён и локальному имени с учётом символьных ссылок, как в B83.

Проверка ссылок на удаляемые части распознаёт `_rels` и `.rels` в любом
регистре без изменения имён в ZIP. В `bash target/recheck-b82b.sh` все
контрольные примеры дали ожидаемый результат. При двух повторных отказах
`save()` для каждого конфликта исходный файл сохранился без временных файлов.

После пересборки та же выборка pytest дала 232 passed, отдельно `-k pivot`
— 107 passed. Прошли Rust-тест Pivot, fmt, clippy и Ruff. У mypy остаются
34 ошибки вне изменённых строк.

### Регистр имён файлов связей

На сборке `55e150a` при `_RELS` или `.ReLs` у второго выходного листа без
`pivotTableParts` разрешалась вставка строки в Pivot. Очистка первого листа
пыталась удалить общий cache. При том же изменении имени файла связей
определения cache после очистки в ZIP оставались его связи и records.

Reader и патчер находят файл связей Worksheet, определения Pivot и cache
без учёта регистра ASCII и используют его исходное имя из ZIP. Дубли имён,
различающиеся регистром, отклоняются при открытии. На выходном листе
проверены добавление и чтение Link, включая `scan_batches` с metadata,
создание и удаление Table, защита диапазона и очистка. При очистке
сохраняются сторонние связи `urn:vendor/table` и `urn:vendor/pivotTable`.
Если такая связь указывает на удаляемую часть, сохранение выдаёт `OSError`.
Имя `xl/_rels/workbook.xml.rels` по-прежнему требуется в исходном регистре.

После пересборки на CPython 3.14 прошли 253 теста прежней выборки, из них
128 по `-k pivot`. С добавлением `or load_limit or depth_limit or link or clear_worksheet or worksheet_clear`
прошли 452 теста. Проверены корректный MIME records при точном лимите
глубины и приоритет ошибки глубины над неверным MIME. Контрольные примеры
`target/recheck-b82{,b,mixed,mixed-link,table}.sh` дали ожидаемые результаты.
Прошли три Rust-теста по фильтрам `pivot` и `link`, fmt, clippy, Ruff и
прямой `mypy tests/e2e/installed/workbook.py` после T26.
