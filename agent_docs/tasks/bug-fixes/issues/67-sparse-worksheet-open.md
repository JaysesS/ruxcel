# 67. Исключить аварийное завершение при чтении разреженного Worksheet

Type: task
Status: resolved
Blocked by: 56, 65

## What to build

Разбирать разреженные значения и Formula по фактическим координатам, без выделения памяти на весь прямоугольник листа. Сохранить распределение ответственности между calamine и OOXML, публичные сигнатуры и LoadLimits. Не вводить произвольный предел числа пустых ячеек. Это устранение аварии, замеры не требуются.

## Проблема и воспроизведение

На `ce7e99d` через установленный Python API. При независимой проверке [59](59-worksheet-integer-input-errors.md) на обычной книге с тремя текстами в A1, XFD1, A1048576 вызов `Workbook.open_read_bytes` завершил отдельный процесс Python с `memory allocation of 549755813888 bytes failed`. На этом входе `worksheet_range` строит плотный прямоугольник между занятыми позициями. `worksheet_formula` необходимо проверить на такое же поведение. **Не повторять аварийный сценарий без изоляции и жёсткого предела памяти.**

## Ожидаемое поведение и Acceptance criteria

- [x] Подтвердить причину малой безопасной проверкой. Не проводить нагрузочных запусков и не замерять память или время. Для теста с риском исчерпания памяти использовать дочерний процесс с ограничением адресного пространства и запрещённым core dump либо доказать отсутствие плотного пути без запуска на предельном входе.
- [x] Проверить значения и обычные Formula на удалённых координатах, координаты с ненулевым началом, пустоты, Style, cache, shared Formula, даты, ссылки и ошибки чтения. Не создавать сплошной диапазон для значений или выражений. Сверить `open_read`, `open_edit` и Template по bytes и пути, повторное сохранение и ZIP/XML.
- [x] Соблюдать [границу Workbook IR](../../../adr/0006-independent-workbook-ir-before-first-release.md). Оставить calamine источником значений и обычных выражений, сохранить контроль индексов [65](65-shared-strings-reader.md) и групп Formula [56](56-shared-formula-relative-references.md).

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

В calamine 0.26.1 и `worksheet_range`, и `worksheet_formula` вызывают `Range::from_sparse`, где создаётся вектор на весь прямоугольник. В установленном пакете на `4fad46b` тест с двумя текстами в B2 и XFD2049 завершил дочерний процесс с `memory allocation ... failed`. После замены чтения значений этот тест прошёл, а две Formula без cache на тех же позициях отдельно воспроизвели отказ. Оба случая запускались только на Linux с жёстким `RLIMIT_AS` 256 МиБ и `RLIMIT_CORE=0`. Предельный вход из исходного отчёта не запускался.

В `src/adapters/ooxml.rs` оба прохода используют `worksheet_cells_reader` и абсолютные координаты `next_cell` и `next_formula`. На листах с shared Formula выражения по-прежнему читает OOXML, он же проверяет sharedStrings, читает cache и метаданные. Workbook IR, API и LoadLimits не менялись.

После каждого изменения Rust выполнен `bash target/ruxcel-rebuild.sh`. Все 6 новых случаев прошли, включая переносимые проверки пути и bytes для чтения, редактирования и Template, повторного сохранения, ZIP/XML, пропусков, Style, cache, даты, Link и ошибок значений и Formula.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'open_sparse_worksheet or shared_formula or shared_string or date_1904 or formula_cache or open_rejects_load_limit or worksheet_readers_reject_missing_root or open_edit_writes_first_cell_in_empty_sheet or out_of_range_date_serial or reader_rounds_datetime or open_edit_adds_missing_cells_for_all_value_types'` — 129 passed.
- `cargo test --offline --locked --manifest-path src/adapters/Cargo.toml --lib ooxml::` — 16 passed.
- Пройдены `cargo fmt` и `cargo check` для adapters, корневой `cargo clippy --locked --offline --all-targets -- -D warnings` и `ruff-check`.
- Отдельный `cargo clippy --manifest-path src/adapters/Cargo.toml --offline --locked --lib -- -D warnings` указал на три неизменённые строки `ooxml.rs` (2523, 2857, 2913). При явном запуске mypy для исключённого из общей проверки `tests/e2e/installed/workbook.py` до и после изменений одинаковые 29 диагностик.

### После ревью `a054218`

Флаг `-I` скрывал от дочерних процессов B67 и B34 путь к установленной сборке, который внешний pytest передаёт через `PYTHONPATH`. Теперь оба теста передают путь к `ruxcel.__file__` аргументом. Дочерний процесс добавляет каталог пакетов в начало `sys.path` перед импортом и сверяет загруженный файл с родительским. Сохранены `-I`, пустое окружение и ограничения ресурсов.

На CPython 3.14 с отдельной копией пакета в `target/`, выбранной через `PYTHONPATH`, проверка совпадения файлов до исправления упала во всех трёх случаях, после исправления прошла во всех трёх. В основной среде `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'open_sparse_worksheet or workbook_save_preserves_target_on_write_failure'` — 7 passed. Пройден `ruff-check`, новых диагностик mypy нет.
