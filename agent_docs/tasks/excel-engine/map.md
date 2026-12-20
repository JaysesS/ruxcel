# Excel Engine — карта задач

Нормативный контекст: [spec](spec.md), [глоссарий](../../CONTEXT.md),
[сводка первого релиза](../release-readiness.md). Сверка 2026-12-18.

Статус и Blocked by в issue — источник истины. needs-info означает
зависимость от записанного ответа; ready-for-agent допускает технические
зависимости, поэтому перед работой нужно проверить их завершение.

## Код и приёмка

- [54. Провести полный прогон возможностей Ruxcel перед релизом](issues/54-full-feature-run.md) — claimed.
- [52. Проверить выбор ZIP64 и совместимость итоговых XLSX с Excel](issues/52-zip64-compatibility.md) — resolved. [Шесть малых образцов](issues/52-zip64-compatibility.md#образцы-для-e46) переданы в E46. Переполнение исправлено в [B108](../bug-fixes/issues/108-classic-zip-output.md#answer).
- [53. Проверить условия включения ZIP64](issues/53-conditional-zip64-output.md) — ready-for-agent, после 52, 46 и B108. До подтверждения действует отказ по L4.
- [49. Применить лимиты к потоку и сверить все способы открытия](issues/49-enforce-streaming-limits.md) — resolved. [L1, L2 и L5](issues/49-enforce-streaming-limits.md#answer) проверены на path и bytes, включая поздний отказ и typing.
- [50. Завершить код библиотеки и автоматическую проверку перед замерами](issues/50-code-acceptance.md) — resolved. [Проверены](issues/50-code-acceptance.md#answer) 34 сценария, 2 888 E2E, wheel и sdist рабочей сборки 4f8a69497911.
- [51. Снять обязательные внутренние baseline на принятом коде](issues/51-release-baselines.md) — resolved. [I1–I3](issues/51-release-baselines.md#answer) на 4f8a69497911, 40 прогревов и 200 замеров.
- [34: Вставка строк с обновлением formulas](issues/34-insert-rows-with-formula-updates.md) — resolved. [436 проверок](issues/34-insert-rows-with-formula-updates.md#answer) прошли, сверка с Excel остаётся в 46.
- [40: Публичные границы и compatibility verification](issues/40-public-limits-and-compatibility-verification.md) — resolved. [Автоматическая приёмка](issues/40-public-limits-and-compatibility-verification.md#answer) включает 2 892 E2E и I1–I3. Результаты Excel учитываются отдельно в 46.
- [41: Подготовка PyPI-релиза](issues/41-prepare-pypi-release.md) — ready-for-human. [Проверены](issues/41-prepare-pypi-release.md#кандидат-73d0f95c9654-от-19-декабря-2026-года) Linux x86_64 и состав P5.1. Остались чистая ревизия, полная матрица и TestPyPI.

## Ожидают выполнения человеком

- [42: Публикация первого релиза в PyPI](issues/42-publish-first-release-to-pypi.md) — ready-for-human.
- [46: Выполнить приёмку в desktop Excel](issues/46-desktop-excel-acceptance.md) — ready-for-human, отложена. [Комплект для Windows 11](issues/46-desktop-excel-acceptance.md#answer) содержит [промпт](windows-excel-prompt.md), 23 книги, [чек-лист](desktop-excel-checklist.md) и [форму](desktop-excel-results.txt).

## Выполнено в указанном scope

- [01: Импортируемый пакет ruxcel](issues/01-importable-package.md) — resolved.
- [02: Сборка wheel и sdist](issues/02-build-wheel-and-sdist.md) — resolved.
- [03: Создание пустого Workbook](issues/03-create-empty-workbook.md) — resolved.
- [04: Добавление явного Worksheet](issues/04-add-explicit-worksheet.md) — resolved.
- [05: Сериализация нового Workbook в bytes](issues/05-serialize-new-workbook-to-bytes.md) — resolved.
- [06: Сохранение нового Workbook в файл](issues/06-save-new-workbook-to-path.md) — resolved.
- [07: Открытие Workbook из bytes в read-only режиме](issues/07-open-read-workbook-from-bytes.md) — resolved; mutation read-only книги отклоняется до изменения состояния.
- [08: Открытие Workbook из файла в read-only режиме](issues/08-open-read-workbook-from-path.md) — resolved; path и bytes используют общую read-only семантику.
- [09: Получение Worksheet из ReadWorkbook](issues/09-get-worksheet-from-read-workbook.md) — resolved; именованный лист сохраняет read-only семантику.
- [10: Получение Cell и пустого raw value](issues/10-get-cell-and-empty-raw-value.md) — resolved.
- [11: Чтение text raw value из XLSX](issues/11-read-text-raw-value.md) — resolved.
- [12: Запись text в Cell](issues/12-write-text-to-cell.md) — resolved.
- [13: Немедленное чтение результата write](issues/13-read-write-result-before-save.md) — resolved.
- [14: Запись и чтение number](issues/14-write-and-read-number.md) — resolved.
- [15: CellType и typed number accessor](issues/15-cell-type-and-number-accessor.md) — resolved.
- [16: Boolean values](issues/16-boolean-values.md) — resolved.
- [17: Blank, null и пустая строка](issues/17-blank-null-and-empty-text.md) — resolved.
- [18: Date и datetime values](issues/18-date-and-datetime-values.md) — resolved; проверены 1900/1904, microseconds и invalid serials.
- [19: Formula values](issues/19-formula-values.md) — resolved; public Formula cache contract verified.
- [20: Link и ExcelError values](issues/20-link-and-excel-error-values.md) — resolved; Link value object и ExcelError verified.
- [21: Минимальное редактирование открытого XLSX](issues/21-open-edit-and-patch-basic-values.md) — resolved; open/edit text and number verified.
- [22: Предупреждения best-effort editing](issues/22-best-effort-edit-warnings.md) — resolved.
- [23: Базовый Style и number formats](issues/23-basic-style-and-number-formats.md) — resolved; full direct Style and format priority verified.
- [24: Patch Style и named styles](issues/24-patch-style-and-named-styles.md) — resolved; UNSET, named style registry for edit workbooks and Range application verified.
- [25: Размеры строк/колонок и freeze panes](issues/25-layout-dimensions-and-freeze-panes.md) — resolved; new and edit round-trip covered.
- [26: Merge и unmerge](issues/26-merge-and-unmerge.md) — resolved; merge, unmerge and open-edit XML cleanup verified.
- [27: Cell clear и Worksheet clear](issues/27-cell-clear-and-worksheet-clear.md) — resolved; Cell and Worksheet clear semantics verified.
- [28: Range и запись row/column/matrix](issues/28-range-row-column-and-matrix-write.md) — resolved; WriteBlock materialization, scalar contract and Range merge verified.
- [29: fill_range и ленивые style-blocks](issues/29-fill-range-and-lazy-style-blocks.md) — resolved; scalar fill and ordered lazy style-block materialization verified.
- [30: NumPy и memoryview matrix input](issues/30-numpy-and-memoryview-input.md) — resolved.
- [31: Arrow, pandas и Polars adapters](issues/31-arrow-pandas-and-polars-adapters.md) — resolved; Arrow/pandas/Polars write, scalar mapping и `SortKey` по имени или 1-based индексу проверены.
- [32: Streaming row reader](issues/32-streaming-row-reader.md) — resolved.
- [33: Formula groups](issues/33-formula-groups.md) — resolved.
- [35: Создание и чтение Excel Table](issues/35-create-and-read-excel-table.md) — resolved; TableSpec formats and native round-trip verified.
- [36: Изменение, totals и сортировка Excel Table](issues/36-edit-totals-and-sort-excel-table.md) — resolved; totals, stable body sorting and native deletion verified.
- [37: Совместимость Pivot table и sortState](issues/37-preserve-pivot-tables-and-sort-state.md) — resolved; Pivot/sortState E2E round-trip and source schema limits verified.
- [38: Template scalar rendering](issues/38-template-scalar-rendering.md) — resolved; Template entry points and safe formula rendering verified.
- [39: Template repeating rows](issues/39-template-repeating-rows.md) — resolved; opened-package repeating rows and Link/style round-trip verified.
- [43: WorkbookDefaults и форматы semantic values](issues/43-workbook-defaults.md) — resolved; semantic format overrides and bytes round-trip verified.
- [44: Барьер production PyPI-релиза](issues/44-production-release-gate.md) — resolved.
- [45: Матрица поддержки первого релиза](issues/45-release-support-matrix.md) — resolved.
- [47: Уточнить недостающие публичные сигнатуры](issues/47-public-api-decisions.md) — resolved.
- [48. Как применять LoadLimits при scan_batches](issues/48-streaming-load-contract.md) — resolved. [Решения L1 и L2](issues/48-streaming-load-contract.md#answer) закрепляют именованный параметр и поэтапную проверку.

Закрытые базовые задачи не означают готовность всей возможности. Итоговую
матрицу проверяет 40; desktop Excel — 46; подготовку и публикацию — 41–42.
Production PyPI из 42 требуется перед публикацией пользовательского
сайта из [tech-debt/10](../tech-debt/issues/10-write-user-docs-and-examples.md),
но локальная сборка сайта не является blocker для 41 или 42.
