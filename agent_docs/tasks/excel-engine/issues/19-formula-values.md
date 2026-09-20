# 19: Formula values

Type: task
Status: resolved
Blocked by: 15

## What to build

Пользователь может записывать и читать Formula expression с optional cached value, не ожидая вычисления внутри Ruxcel.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила Formula и [глоссарий Ruxcel](../../../CONTEXT.md). Cached value не считается актуальным результатом; сгенерированный Workbook должен запросить пересчёт в Excel.

## Acceptance criteria

- [x] Formula сохраняется как нативная Excel formula и читается через typed accessor.
- [x] Библиотека не вычисляет formula и не обещает актуальность cached value.

## Предыдущая реализация

Formula сериализуется нативно, читатель восстанавливает expression через `cell.formula`, а вычисление и cached value не выполняются библиотекой.

## Аудит 2026-09-11

Formula value object и чтение optional cache завершены в
[bug-fixes/11](../../bug-fixes/issues/11-cell-formula-cache-accessors.md).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Принятый API

[47 Q2](47-public-api-decisions.md#q2--formula-link-и-template-options)
определяет `Formula` и cache contract; остаются только технические зависимости.

## Answer

`Formula(expression, cached_value=None)` поддерживает text, number, boolean и
`ExcelError` cache; отсутствие cache отличается от пустого text cache. Строковая
сокращённая форма `formula="..."` сохраняет совместимое native Excel значение
cache. Expression и cache round-trip без вычисления формулы библиотекой.
