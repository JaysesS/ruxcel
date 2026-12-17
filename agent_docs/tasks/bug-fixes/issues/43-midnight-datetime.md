# 43. Сохранить тип DATETIME для полуночи с форматом даты и времени

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Различать DATE и DATETIME для известных форматов по контракту. Нулевая дробная часть serial сама по себе не определяет тип.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Записать `date(2025, 1, 1)` и `datetime(2025, 1, 1)` с форматами по умолчанию. При чтении оба значения имеют тип DATE, хотя у второго формат `yyyy-mm-dd hh:mm:ss`.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить обычное чтение и streaming для date и datetime в полночь, эпохи 1900 и 1904.
- [ ] Сохранить правила для serial 60, time-only, duration и числа вне диапазона, проверить round-trip.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При ревью [40](40-full-style-serialization.md) на `6cb74cc` подтверждено и для streaming. В книге с `datetime(2025, 1, 1)` в A1 потоковый reader возвращает DATETIME. В `xl/styles.xml` достаточно заменить пробел после `<numFmt` переводом строки или выполнить `ElementTree.tostring(ElementTree.fromstring(xml),encoding='unicode')`, чтобы поток вернул NUMBER. Проверить обе формы XML для DATE и DATETIME. Использовать разбор numFmt и xf из задач 40 и 61, где возможно.
