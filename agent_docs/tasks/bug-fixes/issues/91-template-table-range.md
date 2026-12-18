# 91. Согласовать диапазон Table после повторения строк выше неё

Type: task
Status: resolved
Blocked by: 29, 47

## What to build

При изменении координат таблицы вне повторяемого блока сохранять фактические границы Table и фильтра. Учитывать спецификацию исходной таблицы и сохранять её оформление.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. На листе S задать A1:A3 со строками `{{#items}}`, `{{item.a}}`, `{{/items}}`. В A5 создать таблицу Items с заголовком V и двумя числами. Открыть через `open_template_bytes`, подставить один элемент. В памяти Table занимает A3:A5, но в XML Table и autoFilter остаётся A5:A7. Подтверждено также с 0 и 4 элементами.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить 0, 1 и несколько элементов при открытии и компиляции шаблона, включая новую книгу. Сопоставить диапазоны в памяти, листе, XML Table и при повторном открытии.
- [x] Проверить несколько таблиц и блоков, неизменность незатронутых объектов и исходного шаблона, повторную сериализацию и связи XLSX. Сохранить запрет пересечения Table и блока.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

При повторе строк `TemplateService` сдвигал `TableData`, но патчер пропускал
исходный XML таблицы без изменений спецификации. В исходной сборке проверка
0, 1 и 4 элементов дала 6 отказов для `open_template_bytes` и
`Template.compile(open_edit_bytes(...))`. Три проверки новой книги прошли.

Теперь патчер на листах с повтором сравнивает исходный `ref` с итоговым
диапазоном. При сдвиге он обновляет `ref` таблицы и существующего `autoFilter`,
исключая строку итогов из фильтра. Если фильтра нет, он не добавляется.
Для явных изменений спецификации сохранён обычный путь `apply_spec`.

Проверены диапазоны до и после `commit()`, значения и оформление, XML листа
и таблицы, повторное сохранение и открытие, связи XLSX. На двух блоках и трёх
таблицах проверены независимые результаты `render`, нулевой суммарный сдвиг,
фильтр без `ref`, отсутствие фильтра, строка итогов без формулы и смена стиля
после рендера. Пересечение таблицы и блока по-прежнему даёт `ValueError`.
Сдвиг `sortState` рассматривается в задаче 99.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли 13 проверок задачи
и расширенная выборка из 62 проверок, включая эти 13.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'template_moves_table or template_rejects_table_inside_repeating_rows or template_repeating_rows_update_sheet_dimension or template_repeats_rows or opened_template_repeats_rows_in_package or template_rejects_moving or template_snapshots_batch_writes_and_styles or table_totals_patch or table_without_header_row or open_edit_apply_spec_removes_and_restores_table_totals or template_preserves_source_xf_after_removing_table_format or template_respects_general_table_column_without_restoring_overrides' --tb=short
cargo test --manifest-path src/adapters/Cargo.toml --locked --offline writes_and_updates_table_xml
cargo fmt --manifest-path src/adapters/Cargo.toml -- --check
cargo clippy --manifest-path src/adapters/Cargo.toml --locked --offline --lib -- -D warnings
UV_CACHE_DIR=target/check-cache UV_PROJECT_ENVIRONMENT=target/ruxcel-check UV_NO_SYNC=1 uv run mypy tests/e2e/installed/workbook.py
target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py
```

Прошли один тест адаптера, проверки формата Rust, Clippy, mypy и Ruff.

### После ревью `dab58a5`

На `3ea77aa` в 6 из 8 проверок с несколькими блоками фильтр захватывал
строку итогов. Чтение Table теперь разбирает `totalsRowCount` как число
после удаления пробелов (`"01"`, `" 1 "`) и убирает пробелы вокруг
`totalsRowShown` (`" true "`). Явный `totalsRowShown` сохраняет приоритет.
Проверены диапазон фильтра и наличие итогов до и после открытия. Отказ при
пересечении блока с таблицей проверен дважды на том же Template. При
`Template.compile` дополнительно проверена сохранность исходной книги.

После пересборки прошли все 8 случаев и 58 проверок расширенной выборки,
включая эти 8. Повторно прошли тест адаптера, cargo fmt, Clippy, mypy и Ruff.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'template_moves_table or template_rejects_table_inside_repeating_rows or table_totals or table_without_header_row or reads_totals_with_one_attribute or table_writes_all_totals_functions' --tb=short
```
