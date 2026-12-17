# 52. Требовать commit перед сдвигом данных через add_table

Type: task
Status: resolved
Blocked by: 31, 35

## What to build

До вставки заголовка или сортировки существующих данных проверять требование `Workbook.commit()` по общему правилу перемещения уже записанных ячеек.

## Проблема и воспроизведение

На `7ebc597` через установленный Python API. Записать `Report!A1=33`, выполнить `commit()`. На другом листе записать `write_matrix('B2', [[Formula('=Report!A1', 33)]])`. Без `commit()` вызвать `report.add_table('A1:A1', TableSpec(headers=['Name']))`. Значение смещается в A2, а Formula после открытия указывает на заголовок.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить атомарный отказ до commit для обеих операций с отложенной записью, в том числе на другом листе.
- [x] После commit вставка сдвигает данные и ссылки в новой и открытой книге, сортировка работает. Без сдвига и сортировки требование не расширять.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

`Worksheet.add_table` пропускал проверку отложенных записей Workbook. При
вставке заголовка число смещалось в A2, а отложенная Formula на другом
листе сохраняла ссылку на A1. Сортировка также проходила без `commit()`.

Теперь при отложенных записях на любом листе явные `headers` или непустой
`sort_by` приводят к `ValueError` до обработки диапазона. С готовой строкой
заголовков без сортировки `commit()` по-прежнему не нужен. Условие описано
в документации метода и в `ruxcel.pyi`.

На установленном wheel CPython 3.14 до каждого исправления падали четыре
сценария соответствующей операции. После пересборки проверены новая и
открытая Workbook, запись на том же и другом листе, неизменность ячеек,
Tables и частей XLSX при отказе. После `commit()` ссылка в модели, XML
и повторно открытой книге указывает на A2, сортировка учитывает запись.

После ревью обе операции проверены сразу после `write_matrix` и отдельно
после `to_bytes()`, который материализует отложенные записи без `commit()`.
Во втором варианте дополнительно сравниваются части XLSX до и после отказа.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'test_add_table_requires_commit'` — 16 passed.
- Та же команда с `-k 'table or sort or test_insert_rows_preserves_valid_freeze_panes or test_insert_rows_rejects_freeze_panes_overflow'` — 337 passed.
- Прошли `cargo fmt -- --check`, `cargo clippy --locked --offline --all-targets -- -D warnings`, `mypy scripts/*.py ruxcel.pyi` и `ruff-check`.
