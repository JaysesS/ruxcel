# 40: Публичные границы и compatibility verification

Type: task
Status: resolved
Blocked by: 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39

## What to build

Пользователь получает безопасные границы загрузки, единые диагностические ошибки и подтверждённую совместимость созданных и отредактированных XLSX.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Testing Decisions, matrix scope и [глоссарий Ruxcel](../../../CONTEXT.md). `LoadLimits` нельзя полностью отключить; главный test seam — публичный Python API с bytes round-trip и независимой ZIP/XML-проверкой.

## Acceptance criteria

- [x] Превышение LoadLimits и неверные публичные входы дают TypeError, ValueError или OSError с контекстом операции.
- [x] Regression fixtures, ZIP/XML validation и desktop Excel checklist покрывают согласованный scope.

## Answer

`LoadLimits` выполняет предзагрузочную проверку ZIP/XML для всех Workbook open
API; e2e проверяет package relationships и content types, а ручной checklist
находится в `desktop-excel-checklist.md`.
