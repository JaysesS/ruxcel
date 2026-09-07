# 15: CellType и typed number accessor

Type: task
Status: resolved
Blocked by: 14

## What to build

Пользователь может определить тип numeric Cell через `cell.type` и получить исходное число через `cell.number`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), контракт CellType и [глоссарий Ruxcel](../../../CONTEXT.md). Неподходящий typed accessor обязан завершаться TypeError.

## Acceptance criteria

- [ ] Numeric Cell имеет тип `CellType.NUMBER` и возвращает число через `cell.number`.
- [ ] Вызов `cell.number` для ячейки другого типа завершается TypeError.

## Answer

`CellType` предоставляет `NUMBER`, а `cell.number` возвращает значение только для numeric Cell; для других типов он выдаёт `TypeError`.
