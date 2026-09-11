# 16: Boolean values

Type: task
Status: resolved
Blocked by: 15

## What to build

Пользователь может записывать и читать Excel boolean как отдельный семантический тип, не смешивая его с number.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила scalar mapping и [глоссарий Ruxcel](../../../CONTEXT.md). Bool не является числом в публичной модели Ruxcel.

## Acceptance criteria

- [x] Boolean записывается и переживает XLSX round-trip как boolean.
- [x] `cell.type` и `cell.boolean` возвращают согласованные результаты.

## Answer

Boolean хранится отдельно от number, сериализуется Excel boolean и доступен через `CellType.BOOLEAN` и `cell.boolean`.
