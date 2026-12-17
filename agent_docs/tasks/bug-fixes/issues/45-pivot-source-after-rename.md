# 45. Защитить источник Pivot после переименования Table

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

После переименования все зависимости Pivot используют текущее имя Table. Очистка источника при зависимом Pivot на другом листе отклоняется до изменений.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Создать через `_with_pivot_package` источник Sales на Report и Pivot на другом листе. В `open_edit_bytes` переименовать Table в Revenue через `apply_spec`, вызвать `Report.clear()`. Удаление источника разрешено вопреки ADR-0003.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить отказ `clear` и `delete` после одного и двух переименований, сохранность данных, cache source и relationships после повторного открытия.
- [ ] Проверить допустимую очистку при отсутствии внешней зависимости по [ADR-0003](../../../adr/0003-pivot-dependency-rules.md).

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
