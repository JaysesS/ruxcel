# 43: WorkbookDefaults и форматы semantic values

Type: task
Status: resolved
Blocked by: 03, 18, 23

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

- [x] `WorkbookDefaults` экспортируется в Python API и type stubs, а
  `Workbook.new(defaults=..., named_styles=...)` принимает его без изменения
  текущего поведения `named_styles`.
- [x] Без `defaults` используются UTC и текущие дефолты semantic values, кроме
  `money`, чей формат по умолчанию содержит долларовый символ: `$#,##0.00`.
- [x] `WorkbookDefaults` позволяет переопределить Excel format string каждого
  поддержанного semantic type: `number`, `money`, `percent`, `date`,
  `datetime` и `time`.
- [x] `write(time=...)` поддерживает time-only значение и применяет заданный
  `time` format; остальные aliases сохраняют действующую семантику значений.
- [x] Regression-тесты проверяют долларовый money default, каждый override,
  приоритет явного Style и bytes round-trip.

## Answer

`WorkbookDefaults` задаёт timezone и semantic number formats только для новой
Workbook; `time` записывается как Excel time serial с заданным format.
