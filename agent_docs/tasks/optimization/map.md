# Оптимизации Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

## Ожидает решений

- [01 — Отложенная materialization последовательных write](issues/01-deferred-write-coalescing.md):
  needs-info; блокируется методикой и внутренним scalar baseline
  из benchmarks/01. Обязательные lazy blocks остаются в excel-engine/28–29.
- [02 — Устранить повторные ZIP/XML-проходы при I/O XLSX](issues/02-xlsx-io-scan-and-compression.md):
  needs-info; блокируется методикой многолистового I/O и политикой сжатия.
- [03 — Политика ZIP-сжатия переписанных parts](issues/03-zip-compression-policy.md):
  needs-info; требуется выбрать правила сжатия до оптимизации I/O.

## Проверки гипотез ревью 2026-10-10

- [04 — Измерить стоимость повторных insert_rows](issues/04-measure-repeated-row-insertion.md): resolved; измерен рост времени при повторных вставках, создана 06.
- [05 — Измерить стоимость множества repeating rows блоков](issues/05-measure-repeating-template-blocks.md): resolved; рост времени Template.render измерен, создана 07.
- [06 — Не пересоздавать нетронутые ячейки при insert_rows](issues/06-avoid-rebuilding-untouched-sheets-on-row-insert.md): ready-for-agent; baseline в 04.
- [07 — Не пересобирать нетронутые листы для каждого repeating block](issues/07-avoid-rebuilding-untouched-sheets-on-template-render.md): ready-for-agent; baseline в 05.
