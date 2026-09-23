# 35: Создание и чтение Excel Table

Type: task
Status: resolved
Blocked by: 47

## What to build

Пользователь может создать Excel Table над данными или Range и получить уже прочитанную Table по имени.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Excel Table и [глоссарий Ruxcel](../../../CONTEXT.md). `TableSpec` определяет headers/name/style; headers и `header_first_row=True` взаимоисключающие.

## Acceptance criteria

- [ ] `write_matrix`/`write_dataframe` с TableSpec и `add_table` создают нативную Excel Table.
- [ ] `tables()` и `table(name)` дают доступ к Table после XLSX round-trip.

## Предыдущая реализация

`TableSpec`, `Worksheet.add_table`, `write_matrix(..., table=...)` и
`write_dataframe(..., table=...)` создают native Excel Table. `tables()` и
`table(name)` возвращают Table с именем, диапазоном и headers после round-trip.
Структурная вставка строк не может пересекать Table и сдвигает Table целиком.

## Аудит 2026-09-11

Новые Tables из open_edit не сериализуются. TableSpec не имеет column_formats (src/lib.rs:151); чтение и запись полного набора Table metadata требуют повторной приёмки.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q3 — TableSpec](47-public-api-decisions.md#q3--tablespec).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

`TableSpec.column_formats` validates built-in Table metadata, applies direct number formats and restores them after XLSX round-trip. Native Tables created in new and open-edit Workbooks are verified.
