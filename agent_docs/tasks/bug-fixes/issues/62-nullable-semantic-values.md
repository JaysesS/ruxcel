# 62. Записывать пропущенные скалярные значения как Blank

Type: task
Status: ready-for-agent
Blocked by: 40

## What to build

Соблюдать [правило scalar](../../excel-engine/spec.md#implementation-decisions) для `None`, pandas `NA` и `NaT`. Пропущенное значение записывает Blank с сохранением прямого Style. Формат semantic alias не назначается пропущенному значению. Сохранить требование `blank=True`, ровно одного известного alias и проверки обычных значений.

## Проблема и воспроизведение

На `ef255c0` через установленный Python API. На ячейке с прямым оформлением передать `money=None` или `percent=None`. `Worksheet.write` возвращает TypeError. При передаче pandas `NA` и `NaT` в `text`, `number`, `boolean`, `date`, `datetime`, `time`, `money`, `percent`, `formula`, `link` либо `error` получаются TypeError или ValueError. Это расходится с правилом для пропущенных scalar, проверенным при ревью [40](40-full-style-serialization.md).

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить для Worksheet.write все aliases с пропущенными значениями, новую и открытую Workbook, commit и повторное открытие, исходные значения, форматы и ссылки. Сравнить соседний batch-путь записи тех же scalar. Не смешивать с пустым текстом из [42](42-empty-text-round-trip.md).
- [ ] Не принимать неизвестный alias, `blank=None` или `blank=False`, сохранить отказы для NaN и бесконечности как чисел. Не приравнивать к NA обычные строки и объекты по их текстовому представлению.
- [ ] Согласовать stubs и описания, не ослабляя проверку остальных входов. Учесть необязательность pandas. Не вводить новых аргументов или обязательных зависимостей.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
