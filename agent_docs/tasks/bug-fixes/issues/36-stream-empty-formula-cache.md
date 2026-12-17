# 36. Потоковое чтение теряет пустой строковый cache Formula

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Пользователь streaming отличает пустой строковый результат Formula от
отсутствующего cache теми же признаками, что и при обычном чтении.

## Воспроизведение

Сохранить соседние Formula с отсутствующим cache и с `cached_value=""`.
Убедиться в XML, что один cache отсутствует, а другой представлен явным
пустым строковым результатом. Открыть через `open_read_bytes` и `scan_batches`.

По коду `6dfa5e9` потоковый reader считает cache присутствующим только для
непустого текста. Проверить, различает ли `BatchCell.has_cached_value` эти
случаи. Начать с независимого fixture, чтобы исключить влияние writer.

## Acceptance criteria

- [ ] `has_cached_value` ложно для отсутствующего результата и истинно для
  пустой строки, нуля и false. Прочитанный пустой cache равен `""`, запрос
  отсутствующего cache даёт `TypeError` согласно stub.
- [ ] Сверить path и bytes, оба режима metadata, shared formulas и обычные
  Formula. Сохранить строковое представление `BatchCell.cached_value`.
  Пересчёт и изменение публичной формы API вне задачи.

## Comments
