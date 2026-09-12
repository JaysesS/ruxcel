# 17: Blank, null и пустая строка

Type: task
Status: resolved
Blocked by: 16

## What to build

Пользователь получает различимую семантику `blank=True`, `None`, pandas NA/NaT и `text=""`, не теряя style при записи blank.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), таблицу значений в разделе «Workbook и ячейки», и [глоссарий Ruxcel](../../../CONTEXT.md). Blank отличается от Clear: blank сохраняет style, text-пустота остаётся text.

## Acceptance criteria

- [x] Blank и `text=""` сохраняются как разные Excel-семантики.
- [x] Запись blank не удаляет существующий direct style.

## Answer

`blank=True` и `None` сохраняются как blank, а `text=""` остаётся TEXT с тем же raw value. Style API уже существует; запись blank сохраняет Style в IR.
Сериализацию direct Style подтверждает [bug-fixes/01](../../bug-fixes/issues/01-direct-style-not-serialized.md).
