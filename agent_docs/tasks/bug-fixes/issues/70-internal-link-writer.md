# 70. Сохранять внутренние Link при создании Workbook

Type: task
Status: ready-for-agent
Blocked by: 42, 63

## What to build

Сохранить поддерживаемую форму [внутреннего Link](../../../CONTEXT.md) и отображаемый текст при обеих ветвях сохранения. Согласовать обработку новой книги с чтением существующих ссылок. Не вводить новый синтаксис и не менять исходные `location` без `#`.

## Проблема и воспроизведение

На `183a0dd` через установленный Python API. Записать в `Report!A1` цель, в B2 — `Link('#Report!A1', 'jump')`. В новой Workbook вызов `to_bytes()` заканчивается `ValueError: Unknown/unsupported url type`. В открытой Workbook патчер успешно записывает тот же `Link` через `location` без внешнего relationship. Подтверждено в ревью [42](42-empty-text-round-trip.md). Пример согласованной формы `#Report!B2` уже есть в `test_workbook_save_preserves_unchanged_source_text`.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить `#Report!A1`, ссылку на другой лист с пробелами и кавычками в имени, подпись, отсутствие подписи и пустую подпись. Сравнить новую и открытую Workbook, commit и повторное открытие, обычное и потоковое чтение в обоих режимах metadata.
- [ ] Сверить XML ячейки, `location`, отсутствие лишнего внешнего relationship и сохранность соседних внешних URL с фрагментом. Проверить явные стили, повторное сохранение и замену обычным значением. Не выдавать XML-проверку за ручной переход в Excel.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
