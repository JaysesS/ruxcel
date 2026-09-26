# 39: Template repeating rows

Type: task
Status: resolved
Blocked by: none

## What to build

Пользователь может повторять группы строк Template через `{{#items}}` / `{{/items}}` с предсказуемой валидацией и копированием Link.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Template и [глоссарий Ruxcel](../../../CONTEXT.md). Markers занимают отдельную непустую строку; nesting/intersection запрещены, пустая коллекция удаляет block, а block не пересекает merge или Table.

## Acceptance criteria

- [ ] 0/1/N элементов создают согласованный набор строк и удаляют marker-строки.
- [ ] Некорректные blocks и конфликт с merge/Table/Formula завершаются ValueError.

## Предыдущая реализация

`Template.render` разворачивает row blocks, копирует значения, стили, Link и
metadata строк; конфликтующие блоки и Formula отклоняются до изменения результата.

## Аудит 2026-09-11

Базовые repeating blocks реализованы; bug-fixes/16 сохраняет origin для scalar render. Patcher пока не материализует удаление и перестройку XML-строк opened package для repeating rows; это остаётся в scope этой задачи вместе с Link display/relationship. Нужна повторная проверка после завершения 20 и 38.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Ответы, необходимые для закрытия задачи

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

Opened XLSX templates remove source rows before patching rendered values, styles and hyperlinks; 0/1/N rows are verified through bytes round-trip.
