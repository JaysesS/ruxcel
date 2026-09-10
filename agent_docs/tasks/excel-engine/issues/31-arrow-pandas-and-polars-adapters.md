# 31: Arrow, pandas и Polars adapters

Type: task
Status: resolved
Blocked by: 28

## What to build

Пользователь может записывать табличные Arrow, pandas и Polars данные через optional extras с согласованными headers и scalar mapping.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), DataFrame adapters и scalar mapping, а также [глоссарий Ruxcel](../../../CONTEXT.md). pandas и Polars проходят через Arrow; adapters отсутствуют в базовой установке и должны сообщать точную команду установки extra.

## Acceptance criteria

- [x] Поддерживаемые Arrow/pandas/Polars данные записываются с оговорёнными headers без индекса.
- [x] Отсутствующий extra и неподдерживаемая schema завершаются понятной ошибкой.

## Answer

`Worksheet.write_dataframe()` принимает Arrow Table/RecordBatch, pandas и Polars,
передаёт данные через Arrow C Data Interface и записывает headers без индекса.
