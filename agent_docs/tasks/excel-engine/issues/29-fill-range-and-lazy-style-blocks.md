# 29: fill_range и ленивые style-blocks

Type: task
Status: resolved
Blocked by: 28

## What to build

Пользователь может заполнить Range одним значением и применить к Range стили, сохраняя порядок массовых операций.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила OperationLog и Style block, и [глоссарий Ruxcel](../../../CONTEXT.md). `Range.set_style` и `Range.patch_style` ленивы, но reads, `commit()` и сериализация видят согласованный результат.

## Acceptance criteria

- [x] `fill_range` и Range Style-операции сохраняют ожидаемые значения и styles.
- [x] Перекрывающиеся style-blocks соблюдают порядок Python-вызовов до и после `commit()`.

## Answer

`Worksheet.range()` возвращает Range с fill, set_style и patch_style; операции сразу отражаются в Workbook IR в порядке вызовов и сохраняются после `commit()`.
