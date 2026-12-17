# Оптимизации Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

## Правила и полнота

- [08. Согласовать границы попытки и критерий принятия оптимизации](issues/08-iteration-policy.md) — needs-info.
- [09. Связать каждую комбинацию W1 с затратами Ruxcel](issues/09-review-measured-paths.md) — ready-for-agent, после 08 и первичного W1.

До функциональной приёмки 0.1.0 код ради ускорения не менять. Сначала
получить актуальный baseline нужного сценария. Для I6 и I7 результаты
04–05 остаются историей.

## Проверки по сценариям

- [01. Проверить объединение последовательных scalar write](issues/01-deferred-write-coalescing.md) — ready-for-agent, после 08 и I4.
- [02. Проверить сокращение ZIP/XML-проходов многолистовой книги](issues/02-xlsx-io-scan-and-compression.md) — ready-for-agent, после 03, 08 и I5.
- [03. Политика ZIP-сжатия переписанных parts](issues/03-zip-compression-policy.md) — needs-info, после выбора fixture I5.
- [10. Проверить ускорение записи matrix и materialization](issues/10-matrix-materialization.md) — ready-for-agent, после 09.
- [11. Проверить ускорение сохранения новой Workbook в bytes](issues/11-xlsx-write.md) — ready-for-agent, после 09.
- [12. Проверить ускорение выдачи первой строки и полного чтения](issues/12-streaming-latency.md) — ready-for-agent, после 08 и приёмки Excel Engine 40.

## Проверки гипотез ревью 2026-10-10

- [04 — Измерить стоимость повторных insert_rows](issues/04-measure-repeated-row-insertion.md): resolved; измерен рост времени при повторных вставках, создана 06.
- [05 — Измерить стоимость множества repeating rows блоков](issues/05-measure-repeating-template-blocks.md): resolved; рост времени Template.render измерен, создана 07.
- [06 — Не пересоздавать нетронутые ячейки при insert_rows](issues/06-avoid-rebuilding-untouched-sheets-on-row-insert.md): ready-for-agent; повторить 04 после приёмки и решения 08.
- [07 — Не пересобирать нетронутые листы для каждого repeating block](issues/07-avoid-rebuilding-untouched-sheets-on-template-render.md): ready-for-agent; повторить 05 после приёмки и решения 08.
