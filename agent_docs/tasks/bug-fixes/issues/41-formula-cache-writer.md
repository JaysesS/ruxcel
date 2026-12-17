# 41. Сохранить тип и отсутствие cache Formula при записи

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Сериализовать переданный cache с его типом. У Formula без cache не должно появляться значение. Пересчёт остаётся за Excel.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Записать `Formula("=1")`, `Formula("=1", "")` и `Formula("=1", False)` в соседние ячейки новой книги. У всех в XML `<v>0</v>`, при чтении у всех `0.0`.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить отсутствие, пустую и непустую строки, число, bool и ExcelError через XML и обычное чтение.
- [ ] Проверить создание, изменение и повторное сохранение. Потоковый reader проверяет задача 36.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
