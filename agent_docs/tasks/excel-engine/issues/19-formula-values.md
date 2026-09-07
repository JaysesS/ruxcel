# 19: Formula values

Type: task
Status: resolved
Blocked by: 15

## What to build

Пользователь может записывать и читать Formula expression с optional cached value, не ожидая вычисления внутри Ruxcel.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила Formula и [глоссарий Ruxcel](../../../CONTEXT.md). Cached value не считается актуальным результатом; сгенерированный Workbook должен запросить пересчёт в Excel.

## Acceptance criteria

- [ ] Formula сохраняется как нативная Excel formula и читается через typed accessor.
- [ ] Библиотека не вычисляет formula и не обещает актуальность cached value.

## Answer

Formula сериализуется нативно, читатель восстанавливает expression через `cell.formula`, а вычисление и cached value не выполняются библиотекой.
