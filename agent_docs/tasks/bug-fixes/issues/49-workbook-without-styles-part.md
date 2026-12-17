# 49. Открывать книги без необязательного styles part

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Читать книги без стилей с прямым стилем по умолчанию. При редактировании сохранять непротиворечивый пакет, включая добавление прямого стиля.

## Проблема и воспроизведение

На `6a878a8` через установленный Python API. Для листа Sales с числом 24 в B2 убрать необязательный `xl/styles.xml` вместе с relationship и Override. Все три `Workbook.open_*_bytes` сообщают `specified file not found in archive`. Потоковый reader читает 24.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить открытие read, edit и template и обычное сохранение без стилей.
- [ ] Проверить добавление Style и согласованность XML, content types и relationships. Отсутствие части с объявленной, но недействительной связью не следует считать нормой.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
