# Исправления ошибок Ruxcel — карта задач

Нормативный контекст: [spec](spec.md), [глоссарий](../../CONTEXT.md),
[сводка первого релиза](../release-readiness.md). Аудит: 2026-09-11.

Статус и Blocked by в issue — источник истины. needs-info означает
зависимость от записанного ответа; ready-for-agent допускает технические
зависимости, поэтому перед работой нужно проверить их завершение.

## Решены

- [01: Direct Style не сериализуется при write](issues/01-direct-style-not-serialized.md) — resolved; direct number_format, bold и color пишутся в new и best-effort edit XLSX.
- [02: Best-effort edit не записывает новые ячейки и типы](issues/02-open-edit-write-cells-and-types.md) — resolved; patcher добавляет отсутствующие ячейки для всех публичных типов и hyperlink relationships.
- [03: Clear с последующей записью теряет данные при best-effort edit](issues/03-open-edit-clear-then-write.md) — resolved; clear удаляет OOXML data/layout/Table parts и сохраняет последующие writes.
- [04: Reset number format сбрасывает font](issues/04-number-format-reset-keeps-font.md) — resolved; reset number_format сохраняет font.
- [05: Merge открытой книги не очищает внутренние XML-ячейки](issues/05-open-edit-merge-clears-interior-cells.md) — resolved; merge очищает sparse interior XML cells и hyperlinks.
- [06: Range.fill допускает неограниченную промежуточную аллокацию](issues/06-range-fill-resource-limits.md) — resolved; limit проверяется до аллокации, scalar пишется без промежуточной матрицы.
- [07: Округление Excel serial datetime создаёт 24-й час](issues/07-datetime-serial-rounding-carry.md) — resolved; reader и streaming округляют до микросекунд и переносят сутки.
- [08: Строковый OOXML-патчер зависит от представления XML](issues/08-ooxml-patcher-accepts-valid-xml.md) — resolved; cell patch не зависит от порядка атрибутов и сохраняет значимые пробелы.
- [09: Layout patch не создаёт пустую строку и не валидирует panes](issues/09-layout-patch-and-freeze-validation.md) — resolved; пустая строка layout добавляется в `sheetData`, panes валидируются до save.
- [10: ReadWorkbook позволяет mutation](issues/10-read-workbook-allows-mutation.md) — resolved; mutation через read-only книгу завершается `TypeError` до изменения состояния.
- [11: Cell formula не предоставляет cached value](issues/11-cell-formula-cache-accessors.md) — resolved; Formula возвращает expression и различает отсутствующий и пустой cache.
- [12: OOXML reader привязан к `sheetN.xml`](issues/12-ooxml-reader-resolves-worksheet-part-by-name.md) — resolved; reader и patcher используют URI part из workbook relationship.
- [13: open_edit не сериализует вставку строк](issues/13-open-edit-insert-rows.md) — resolved; patcher сдвигает OOXML rows, cells, formulas, hyperlinks и Table refs.
- [14: open_edit не создаёт parts для новой Excel Table](issues/14-open-edit-does-not-create-excel-table-parts.md) — resolved; новые и изменённые Table синхронизируют OOXML parts и relationships.
- [15: Pivot range source и package consistency не валидируются](issues/15-pivot-range-source-and-package-validation.md) — resolved; reader валидирует cache/output parts, structural edits защищают range/output, а clear удаляет неиспользуемый cache.
- [16: Template.render теряет origin открытого XLSX](issues/16-template-render-loses-opened-package-origin.md) — resolved; opened Template передаёт origin и scalar patches в OOXML patcher.
- [17: Лимит materialized-ячеек для Range.fill](issues/17-range-fill-limit.md) — resolved; предел 1_000_000 ячеек.
- [19: Публичные stubs расходятся с runtime](issues/19-complete-installed-type-contract.md) — resolved.
- [20: Unit-тесты не собираются после расширения WorkbookState](issues/20-workbook-state-test-initializers.md) — resolved.
- [18: Workbook reader теряет систему дат 1904](issues/18-workbook-date-system-1904.md) — resolved; reader, edit-patcher и streaming используют исходную date system.
- [21: Reader создаёт некорректный datetime для serial вне диапазона Python](issues/21-serial-outside-python-date-range.md) — resolved; serial вне диапазона Python остаётся NUMBER в reader и streaming.
- [22: scan_batches не возвращает строки корректного XLSX](issues/22-scan-batches-returns-no-rows.md) — resolved; scanner использует 0-based границы `BatchConfig` ровно один раз.

Полный Style/API scope остаётся в Excel Engine; bug-задачи исправляют
подтверждённые нарушения уже существующих путей без повторного выбора scope.

## Новые ошибки ревью 2026-10-10

- [23: scan_batches теряет anchor shared formula вне выбранных колонок](issues/23-scan-shared-formula-outside-selected-columns.md) — resolved; исправлено и проверено через публичный API.
- [24: Shared formula с UTF-8 вызывает panic](issues/24-shared-formula-utf8.md) — resolved; исправлено и проверено через публичный API.
- [25: Сортировка открытой Excel Table оставляет direct styles на старых строках](issues/25-opened-table-sort-keeps-direct-styles.md) — resolved; исправлено и проверено через публичный API.
- [26: Параллельные save одного пути используют общий временный файл](issues/26-concurrent-save-temp-file.md) — resolved; уникальные временные файлы и конкурентная запись проверены Rust-тестами.
