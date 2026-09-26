# 43: WorkbookDefaults и форматы semantic values

Type: task
Status: resolved
Blocked by: 03, 18, 23, bug-fixes/01

## What to build

Пользователь может передать `WorkbookDefaults` в `Workbook.new(defaults=...)`,
чтобы задать timezone и default Excel number format для `number`, `money`,
`percent`, `date`, `datetime` и `time`.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md),
разделы «Workbook и ячейки», «Date system» и приоритета number format, а также
[глоссарий Ruxcel](../../../CONTEXT.md). `WorkbookDefaults` относится только к
новой Workbook; `OpenOptions` остаётся настройкой открытия. Явный
`Style(number_format=...)` имеет приоритет над форматом semantic alias, а
alias — над существующим форматом ячейки.

## Acceptance criteria

- [ ] `WorkbookDefaults` экспортируется в Python API и type stubs, а
  `Workbook.new(defaults=..., named_styles=...)` принимает его без изменения
  текущего поведения `named_styles`.
- [ ] Без `defaults` используются UTC и текущие дефолты semantic values, кроме
  `money`, чей формат по умолчанию содержит долларовый символ: `$#,##0.00`.
- [ ] `WorkbookDefaults` позволяет переопределить Excel format string каждого
  поддержанного semantic type: `number`, `money`, `percent`, `date`,
  `datetime` и `time`.
- [ ] `write(time=...)` поддерживает time-only значение и применяет заданный
  `time` format; остальные aliases сохраняют действующую семантику значений.
- [ ] Regression-тесты проверяют долларовый money default, каждый override,
  приоритет явного Style и bytes round-trip.

## Предыдущая реализация

`WorkbookDefaults` задаёт timezone и semantic number formats только для новой
Workbook; `time` записывается как Excel time serial с заданным format.

## Аудит 2026-09-11

Defaults в runtime реализованы, а time overload синхронизирован в `ruxcel.pyi`
задачей bug-fixes/19; writer Date/DateTime задаёт встроенный format вместо полного Style
(src/lib.rs:1935, :1944). Требуется повторная приёмка всех format overrides
через bytes и установленный typing contract, а не только IR.

## Blocking questions

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

WorkbookDefaults semantic formats, explicit Style priority and `time` are verified through bytes round-trip.
