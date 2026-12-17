# 45. Защитить источник Pivot после переименования Table

Type: task
Status: claimed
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
