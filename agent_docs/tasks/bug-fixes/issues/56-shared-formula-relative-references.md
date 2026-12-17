# 56. Сохранить функции и имена при раскрытии shared Formula

Type: task
Status: ready-for-agent
Blocked by: 30, 32

## What to build

Сдвигать только распознанные относительные части A1 в shared Formula. Не изменять функции, имена таблиц и их столбцов, имена листов и литералы.

## Проблема и воспроизведение

На `fd1d752` через установленный Python API. В Other создать shared группу A1:A2 с anchor `LOG10(Report!A2)` и follower в A2 с тем же si. После `Report.insert_rows(2)` в A2 сохраняется `LOG11(Report!A4)`. При `Report!a2` у обеих ячеек выходит `Report!a3`, а `Report!A2+SUM(T[A2])` меняет имя столбца `T[A2]` на `T[A3]`.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить реальную shared Formula с функцией LOG10, lowercase, structured references, абсолютными и смешанными адресами в обеих осях, строковым литералом и quoted Unicode-именем листа. Учитывать ADR-0004.
- [ ] Проверить исходное чтение и scan_batches, межлистовую вставку, повторное сохранение и открытие, независимую проверку формул в XML. Проверить границы без panic и выходов за пределы листа.
- [ ] Согласовать распознавание A1 с [30](30-insert-row-reference-tokens.md) и [32](32-template-formula-range-intersection.md), исключить два расходящихся правила там, где грамматика совпадает.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
