# 35: Создание и чтение Excel Table

Type: task
Status: ready-for-agent
Blocked by: 28, 24

## What to build

Пользователь может создать Excel Table над данными или Range и получить уже прочитанную Table по имени.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Excel Table и [глоссарий Ruxcel](../../../CONTEXT.md). `TableSpec` определяет headers/name/style; headers и `header_first_row=True` взаимоисключающие.

## Acceptance criteria

- [ ] `write_matrix`/`write_dataframe` с TableSpec и `add_table` создают нативную Excel Table.
- [ ] `tables()` и `table(name)` дают доступ к Table после XLSX round-trip.
