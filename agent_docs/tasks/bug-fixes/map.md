# Исправления ошибок Ruxcel — карта задач

Нормативный контекст: [спецификация](spec.md),
[спецификация Excel Engine](../excel-engine/spec.md) и
[глоссарий Ruxcel](../../CONTEXT.md).

## Открытые

- [17 — Лимит materialized-ячеек для Range.fill](issues/17-range-fill-limit.md):
  единственное открытое продуктовое решение; блокирует задачу 06.

- [10 — ReadWorkbook позволяет mutation](issues/10-read-workbook-allows-mutation.md):
  read-only книга возвращает изменяемый Worksheet.
- [11 — Cell formula не предоставляет cached value](issues/11-cell-formula-cache-accessors.md):
  formula accessor теряет cached value и его наличие.
- [12 — OOXML reader привязан к `sheetN.xml`](issues/12-ooxml-reader-resolves-worksheet-part-by-name.md):
  metadata и patcher не используют relationship URI worksheet part.
- [13 — open_edit не сериализует вставку строк](issues/13-open-edit-insert-rows.md):
  structural edit не переносится из Workbook IR в исходный OOXML package.
- [14 — open_edit не создаёт parts для новой Excel Table](issues/14-open-edit-does-not-create-excel-table-parts.md):
  новая Table не сериализуется в исходный OOXML package.
- [15 — Pivot range source и package consistency не валидируются](issues/15-pivot-range-source-and-package-validation.md):
  обычный Pivot source range и связи Pivot parts не моделируются полностью.
- [16 — Template.render теряет origin открытого XLSX](issues/16-template-render-loses-opened-package-origin.md):
  результат Template из open_edit не сохраняет OOXML package origin.

- [01 — Direct Style не сериализуется при write](issues/01-direct-style-not-serialized.md):
  font и number format из `Style` теряются в созданном XLSX и при best-effort edit.
- [02 — Best-effort edit не записывает новые ячейки и типы](issues/02-open-edit-write-cells-and-types.md):
  сохранение поддерживает лишь замену существующих text/number ячеек.
- [03 — Clear с последующей записью теряет данные при best-effort edit](issues/03-open-edit-clear-then-write.md):
  флаг очистки листа подавляет новые patches.
- [04 — Reset number format сбрасывает font](issues/04-number-format-reset-keeps-font.md):
  patch одного поля `Style` меняет несвязанный font.
- [05 — Merge открытой книги не очищает внутренние XML-ячейки](issues/05-open-edit-merge-clears-interior-cells.md):
  Workbook IR и исходный OOXML расходятся после merge.
- [06 — Range.fill допускает неограниченную промежуточную аллокацию](issues/06-range-fill-resource-limits.md):
  допустимый диапазон способен исчерпать память до проверки операции.
- [07 — Округление Excel serial datetime создаёт 24-й час](issues/07-datetime-serial-rounding-carry.md):
  дробная часть serial может округлиться до следующих суток.
- [08 — Строковый OOXML-патчер зависит от представления XML](issues/08-ooxml-patcher-accepts-valid-xml.md):
  корректный порядок атрибутов и пробелы текста могут нарушить edit.
- [09 — Layout patch не создаёт пустую строку и не валидирует panes](issues/09-layout-patch-and-freeze-validation.md):
  best-effort edit не задаёт высоту пустой строки, а panes могут обрезаться.
