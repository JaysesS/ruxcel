# 31: Arrow, pandas и Polars adapters

Type: task
Status: resolved

## What to build

Пользователь может записывать табличные Arrow, pandas и Polars данные через optional extras с согласованными headers и scalar mapping.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), DataFrame adapters и scalar mapping, а также [глоссарий Ruxcel](../../../CONTEXT.md). pandas и Polars проходят через Arrow; adapters отсутствуют в базовой установке и должны сообщать точную команду установки extra.

## Acceptance criteria

- [x] Поддерживаемые Arrow/pandas/Polars данные записываются с оговорёнными headers без индекса.
- [x] Отсутствующий extra и неподдерживаемая schema завершаются понятной ошибкой.

## Предыдущая реализация

`Worksheet.write_dataframe()` принимает Arrow Table/RecordBatch, pandas и Polars,
передаёт данные через Arrow C Data Interface и записывает headers без индекса.

## Аудит 2026-09-11

Базовый Arrow/pandas/Polars путь реализован. Полная приёмка блокируется противоречием контракта сортировки: runtime write_dataframe не имеет независимого sort_by, SortKey принимает только строку (src/lib.rs:3833, :877).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

`write_dataframe()` принимает Arrow Table/RecordBatch, pandas и Polars через
optional extras, пишет headers без index и отвергает неподдерживаемые Arrow
schemas. `SortKey` теперь принимает имя header или 1-based индекс колонки,
согласуя DataFrame Table с решением 47 Q4; публичный stub и e2e-проверки
обновлены.
