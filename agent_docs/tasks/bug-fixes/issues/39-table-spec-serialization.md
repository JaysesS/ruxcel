# 39. Сохранить Style и totals Excel Table в новом XLSX

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Передавать в XLSX выбранный стиль, диапазон и все пять функций итогов. Изменения через `apply_spec` должны переживать сохранение.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Вызвать `write_matrix` с `TableStyleMedium4` и `totals` или добавить итоги через `apply_spec`. В XML оказывается `TableStyleMedium9`, при открытии пропадают функции итогов.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить `test_excel_table_round_trip`, `test_excel_table_apply_spec_sorts_body_atomically`, `test_excel_table_writes_all_totals_functions` без ослабления проверок.
- [ ] Проверить XML, повторное открытие и контроль без итогов, сохранность данных и заголовков.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
