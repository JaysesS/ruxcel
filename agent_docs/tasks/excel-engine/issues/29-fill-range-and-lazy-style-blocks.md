# 29: fill_range и ленивые style-blocks

Type: task
Status: resolved
Blocked by: bug-fixes/17

## What to build

Пользователь может заполнить Range одним значением и применить к Range стили, сохраняя порядок массовых операций.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила OperationLog и Style block, и [глоссарий Ruxcel](../../../CONTEXT.md). `Range.set_style` и `Range.patch_style` ленивы, но reads, `commit()` и сериализация видят согласованный результат.

## Acceptance criteria

- [x] `fill_range` и Range Style-операции сохраняют ожидаемые значения и styles.
- [x] Перекрывающиеся style-blocks соблюдают порядок Python-вызовов до и после `commit()`.

## Предыдущая реализация

`Worksheet.range()` возвращает Range с fill, set_style и patch_style; операции сразу отражаются в Workbook IR в порядке вызовов и сохраняются после `commit()`.

## Аудит 2026-09-11

Range.set_style/patch_style обходят каждую cell немедленно (src/lib.rs:5622, :5643), commit только снимает requires_commit (:539). Это не реализация согласованных lazy style-blocks. fill создаёт промежуточную матрицу; named styles на Range отсутствуют.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Ответы, необходимые для закрытия задачи

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).
- [bug-fixes/17](../../bug-fixes/issues/17-range-fill-limit.md) — принят лимит
  `1_000_000` ячеек на `Range.fill`.

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.

## Answer

`Range.fill` хранится как scalar WriteBlock, а `set_style`,
`set_named_style` и `patch_style` — как последовательные lazy style-blocks.
Публичный e2e-тест проверяет порядок перекрытий до `commit()` и после
round-trip XLSX.
