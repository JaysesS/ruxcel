# 43: WorkbookDefaults и форматы semantic values

Type: task
Status: ready-for-agent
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
