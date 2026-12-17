# 47. Записать формулы итогов Table в открытой Workbook

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Сохранять согласованные итоги в ячейках и метаданных таблицы без изменения соседних данных, как при создании XLSX.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Открыть книгу через `open_edit_bytes` и создать на заполненном листе Excel Table с `totals`. У сохранённой Table диапазон и `spec.totals` есть, но отсутствуют ячейка с SUBTOTAL и `totalsRowCount`. В `autoFilter` попадает и строка итогов.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить создание Table в открытой книге, добавление, изменение и удаление totals через `apply_spec`, отсутствие устаревших формул.
- [ ] Проверить XML, границы filter и Table, сохранность данных, повторное сохранение и открытие для всех поддержанных функций.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
