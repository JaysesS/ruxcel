# 45. Защитить источник Pivot после переименования Table

Type: task
Status: resolved
Blocked by: none

## What to build

После переименования все зависимости Pivot используют текущее имя Table. Очистка источника при зависимом Pivot на другом листе отклоняется до изменений.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Создать через `_with_pivot_package` источник Sales на Report и Pivot на другом листе. В `open_edit_bytes` переименовать Table в Revenue через `apply_spec`, вызвать `Report.clear()`. Удаление источника разрешено вопреки ADR-0003.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить отказ `clear` и `delete` после одного и двух переименований, сохранность данных, cache source и relationships после повторного открытия.
- [x] Проверить допустимую очистку при отсутствии внешней зависимости по [ADR-0003](../../../adr/0003-pivot-dependency-rules.md).

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `c403b58` не прошли 6 из 8 проверок для Sales → Revenue и Sales → Revenue → Sales2.
`Report.clear()` удалял источник, а после `Other.clear()` его удалял и `table.delete()`.
`apply_spec()` теперь обновляет имя у всех зависимых Pivot. Очистка проверяет внешние
зависимости до материализации записей, а патчер берёт текущее имя из метаданных cache.

Отдельно воспроизведены ложная зависимость диапазона на Other от одноимённой Table
и переименование `cacheField name="Sales"` вместе с Table. Reader и патчер читают
только атрибуты `cacheSource/worksheetSource`. Патчер обновляет имя источника
и `refreshOnLoad`, сохраняя поля cache. Проверены префикс XML и одинарные кавычки.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли 22 теста
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or test_open_edit_add_worksheets_preserves_source_package or test_template_render_preserves_opened_package_origin or test_template_snapshots_batch_writes_and_styles'`.
Проверены отказы до и после открытия, данные, relationships, cache source и очистка
после удаления Pivot. Дополнительными проверками через bytes подтверждены
очистка общего листа Table и Pivot и защита при удалении одного из двух Pivot с общим cache.

`cargo test --manifest-path src/adapters/Cargo.toml --locked --offline pivot_tests` — 1 passed.
Прошли Ruff, cargo fmt для корня и adapters, корневой Clippy с `-D warnings`.
Отдельный строгий Clippy adapters сохраняет 3 прежних замечания в `ooxml.rs`
(`type_complexity`, два `useless_conversion`). Явная проверка mypy исключённого
из конфигурации тестового файла дала те же 29 ошибок вне изменений, что на `c403b58`.

### Доработка после ревью 4840c27

На `d1daccd` не прошли 6 проверок расхождения регистра между Table и Pivot source.
Reader теперь сопоставляет имя с существующей Table по правилам `Worksheet.table()`.
Без переименования патчер сохраняет написание исходной ссылки. После смены регистра
или цепочки переименований записывает новое имя. Оба направления расхождения
`Sales` и `sales` проверены до и после повторного открытия.

Две проверки очистки воспроизвели висячую связь Pivot → cache. Удаление Pivot
теперь удаляет и его собственный `.rels`. Отдельный сценарий с двумя Pivot
выявил оставшийся Override при обратном порядке атрибутов. Общий XML-обход
`patch_content_types` удаляет Override каждого удалённого part. При повторном сохранении
cache и records сохраняются до удаления последнего Pivot, затем удаляются вместе со связями.

После пересборки прошли 45 E2E, 1 Rust-тест Pivot, Ruff, оба cargo fmt и корневой Clippy.
Отдельные проверки adapters и mypy дали те же 3 и 29 прежних диагностик.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or test_open_edit_add_worksheets_preserves_source_package or test_template_render_preserves_opened_package_origin or test_template_snapshots_batch_writes_and_styles or table_delete or table_relationships or relationship_content_type'
```

### Доработка после ревью e815a2c

На `bf79394` очистка после переименования оставляла закрывающий тег парного
`Relationship` или `pivotCache`. Повторное открытие заканчивалось `OSError`.
Также удалялась внешняя связь с тем же `Target`, что у cache. Теперь патчер удаляет
целые XML-элементы по ID внутренних связей Pivot. Проверены оба порядка удаления
из двух независимых caches, защита оставшегося источника, удаление пустого
`pivotCaches` и сохранность остальных связей при повторном открытии и записи.

После пересборки прошли 95 E2E, 1 Rust-тест Pivot, Ruff, оба cargo fmt и корневой
Clippy. Отдельный строгий Clippy adapters по-прежнему сообщает о трёх проблемах
в `ooxml.rs`, а mypy тестового файла выдаёт те же 29 ошибок, что на `bf79394`.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or relationship or test_open_edit_add_worksheets_preserves_source_package or test_template_render_preserves_opened_package_origin or test_template_snapshots_batch_writes_and_styles or table_delete'
```
