# 05: Сериализация нового Workbook в bytes

Type: task
Status: resolved
Blocked by: 04

## What to build

Пользователь может получить открываемый Excel XLSX как bytes из нового Workbook с Worksheet.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), особенно правила `to_bytes()` и Testing Decisions, и [глоссарий Ruxcel](../../../CONTEXT.md). Новый Workbook записывается через согласованный writer; `to_bytes()` не использует временный файл.

## Acceptance criteria

- [x] `Workbook.to_bytes()` возвращает непустой XLSX-пакет.
- [x] Полученный пакет содержит созданный Worksheet и открывается независимым XLSX reader-ом.

## Answer

`Workbook.to_bytes()` создаёт XLSX в памяти через `rust_xlsxwriter`; тест открывает
результат независимым reader-ом `calamine` и проверяет Worksheet `Report`.
