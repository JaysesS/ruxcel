# 39: Template repeating rows

Type: task
Status: resolved
Blocked by: 38, 25, 26

## What to build

Пользователь может повторять группы строк Template через `{{#items}}` / `{{/items}}` с предсказуемой валидацией и копированием Link.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Template и [глоссарий Ruxcel](../../../CONTEXT.md). Markers занимают отдельную непустую строку; nesting/intersection запрещены, пустая коллекция удаляет block, а block не пересекает merge или Table.

## Acceptance criteria

- [x] 0/1/N элементов создают согласованный набор строк и удаляют marker-строки.
- [x] Некорректные blocks и конфликт с merge/Table/Formula завершаются ValueError.

## Answer

`Template.render` разворачивает row blocks, копирует значения, стили, Link и
metadata строк; конфликтующие блоки и Formula отклоняются до изменения результата.
