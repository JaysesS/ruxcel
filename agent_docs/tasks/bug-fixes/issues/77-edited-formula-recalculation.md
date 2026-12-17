# 77. Запрашивать пересчёт формул после edit и render

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

При сохранении изменённой или сгенерированной Workbook запрашивать пересчёт при открытии в Excel по [решению Excel Engine](../../excel-engine/spec.md#implementation-decisions). Не вычислять и не заменять cache.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. Сохранить `Report!A1='{{ root.n }}'`, `B1=Formula('=A1+1',42)`. Указать в `xl/workbook.xml` `calcPr` с `fullCalcOnLoad='0'` и `forceFullCalc='0'` либо удалить `calcPr`. После записи числа 10 в A1 через `open_edit_bytes` или `open_template_bytes(...).render({'n':10})` формула и cache 42 остаются. Запрос пересчёта по-прежнему выключен или отсутствует.

## Ожидаемое поведение и Acceptance criteria

- [ ] Проверить новый writer и patch для изменения значения, формулы, структурной правки и Template.render. Проверить отсутствующий и выключенный calcPr, повторное сохранение и открытие, независимый разбор XML.
- [ ] Не дублировать calcPr и не портить порядок элементов, пространства имён, прочие настройки расчёта, cache, Pivot и соседние части. Проверить сохранность неизменённого исходника при no-op. Фактический пересчёт оставить для desktop Excel.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments
