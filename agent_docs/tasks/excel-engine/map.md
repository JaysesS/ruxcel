# Excel Engine — карта задач

Нормативный контекст для всех задач: [спецификация Excel Engine](spec.md), [глоссарий Ruxcel](../../CONTEXT.md) и ADR в [agent_docs/adr](../../adr/).

Задачи упорядочены по приоритету функционала. Блокеры указаны в файлах задач; начинать следует с наименьшей незаблокированной задачи со статусом `ready-for-agent`.

## Следующие действия владельца

- [44 — Барьер production PyPI-релиза](issues/44-production-release-gate.md):
  решить, блокируют ли известные bug-fixes публикацию в production PyPI.
- [41 — Подготовка PyPI-релиза](issues/41-prepare-pypi-release.md): собрать
  release-артефакты, проверить их в чистом окружении и опубликовать в TestPyPI;
  перед этим выбрать лицензию.
- [42 — Публикация первого релиза в PyPI](issues/42-publish-first-release-to-pypi.md):
  после 41 опубликовать подтверждённый релиз `ruxcel` версии `0.1.0`.

## Основа и Cell API

01–20: импортируемый пакет, дистрибутив, Workbook I/O, ReadWorkbook, Worksheet, Cell, text/number и остальные scalar values.

## Редактирование и массовые данные

21–31: best-effort editing, стили, layout, merge/clear, Range, buffers и DataFrame adapters.

## Продвинутый Excel и выпуск

32–42: streaming, Formula groups, строки, Tables, Pivot/sortState, Template, compatibility verification и PyPI.

## Выполнено

- [01 — Импортируемый пакет ruxcel](issues/01-importable-package.md): PyO3 wheel импортируется в чистом Python-окружении и предоставляет версию дистрибутива.
- [02 — Сборка wheel и sdist](issues/02-build-wheel-and-sdist.md): `uv build` выпускает оба дистрибутива, а wheel устанавливается и импортируется в чистом окружении.
- [03 — Создание пустого Workbook](issues/03-create-empty-workbook.md): `Workbook.new()` создаёт пустую редактируемую Workbook без неявного Worksheet.
- [04 — Явный Worksheet](issues/04-add-explicit-worksheet.md): `Workbook.add_worksheet(name)` создаёт именованный Worksheet без active sheet.
- [05 — Сериализация нового Workbook в bytes](issues/05-serialize-new-workbook-to-bytes.md): `Workbook.to_bytes()` возвращает XLSX в памяти с созданными Worksheet.
- [06 — Сохранение нового Workbook в файл](issues/06-save-new-workbook-to-path.md): `Workbook.save(path)` сохраняет XLSX через временный файл рядом с целью.
- [07 — Открытие Workbook из bytes в read-only режиме](issues/07-open-read-workbook-from-bytes.md): `Workbook.open_read_bytes()` возвращает неизменяемый `ReadWorkbook`.
- [08 — Открытие Workbook из файла в read-only режиме](issues/08-open-read-workbook-from-path.md): `Workbook.open_read(path)` возвращает неизменяемый `ReadWorkbook`.
- [09 — Получение Worksheet из ReadWorkbook](issues/09-get-worksheet-from-read-workbook.md): `ReadWorkbook.worksheet(name)` возвращает явно выбранный лист.
- [10 — Получение Cell и пустого raw value](issues/10-get-cell-and-empty-raw-value.md): `Worksheet.cell(address)` возвращает `Cell` с пустым raw value для blank.
- [11 — Чтение text raw value из XLSX](issues/11-read-text-raw-value.md): `cell.value` возвращает текст ячейки из открытого XLSX.
- [12 — Запись text в Cell](issues/12-write-text-to-cell.md): `Worksheet.write(address, text=...)` записывает text и сохраняет его в XLSX.
- [13 — Немедленное чтение результата write](issues/13-read-write-result-before-save.md): текст доступен через `cell.value` сразу и после round-trip.
- [14 — Запись и чтение number](issues/14-write-and-read-number.md): `number` сериализуется как Excel number и читается через raw string.
- [15 — CellType и typed number accessor](issues/15-cell-type-and-number-accessor.md): numeric Cell предоставляет `CellType.NUMBER` и `cell.number`.
- [16 — Boolean values](issues/16-boolean-values.md): boolean сериализуется отдельно от number и читается через `cell.boolean`.
- [17 — Blank, null и пустая строка](issues/17-blank-null-and-empty-text.md): blank/None различаются с `text=""` по типу ячейки.
- [18 — Date и datetime values](issues/18-date-and-datetime-values.md): date/datetime сериализуются через 1900 Excel serial и typed accessors.
- [19 — Formula values](issues/19-formula-values.md): Formula сохраняется нативно и доступна через `cell.formula`.
- [20 — Link и ExcelError values](issues/20-link-and-excel-error-values.md): Link и ExcelError сохраняются нативно и доступны через типизированные accessors.
- [21 — Минимальное редактирование открытого XLSX](issues/21-open-edit-and-patch-basic-values.md): Открытый XLSX допускает изменение text и number через OOXML patcher.
- [22 — Предупреждения best-effort editing](issues/22-best-effort-edit-warnings.md): Неподдерживаемые OOXML-артефакты предупреждают при open_edit и могут быть отключены опцией.
- [23 — Базовый Style и number formats](issues/23-basic-style-and-number-formats.md): Direct Style и number formats доступны через Cell API.
- [24 — Patch Style и named styles](issues/24-patch-style-and-named-styles.md): Разреженные Style patches и library-only named styles доступны через Cell API.
- [25 — Размеры строк/колонок и freeze panes](issues/25-layout-dimensions-and-freeze-panes.md): Layout сохраняется и восстанавливается при round-trip новых и открытых Workbook.
- [26 — Merge и unmerge](issues/26-merge-and-unmerge.md): Merge сохраняет anchor, запрещает запись в неякорные ячейки и сериализуется в XLSX.
- [27 — Cell clear и Worksheet clear](issues/27-cell-clear-and-worksheet-clear.md): Очистка ячейки и листа удаляет содержимое, прямой стиль и layout по контракту.
- [28 — Range и запись row/column/matrix](issues/28-range-row-column-and-matrix-write.md): Row, column и matrix записи создают snapshot входа и сохраняют значения после round-trip.
- [29 — fill_range и ленивые style-blocks](issues/29-fill-range-and-lazy-style-blocks.md): Range заполняет значения и применяет style-операции в порядке вызовов.
- [30 — NumPy и memoryview matrix input](issues/30-numpy-and-memoryview-input.md): `write_matrix` принимает поддерживаемые primitive buffers без DataFrame extra и валидирует недопустимые dtype/layout.
- [31 — Arrow, pandas и Polars adapters](issues/31-arrow-pandas-and-polars-adapters.md): `write_dataframe` записывает поддерживаемые Arrow/pandas/Polars данные через optional extras.
- [32 — Streaming row reader](issues/32-streaming-row-reader.md): `scan_batches` читает XLSX по RowBatch без WorkbookState.
- [33 — Formula groups](issues/33-formula-groups.md): shared groups materialize при edit, array и spill защищены проверками границ.
- [34 — Вставка строк с обновлением formulas](issues/34-insert-rows-with-formula-updates.md): поддерживаемые A1-ссылки и row metadata сдвигаются после `commit()`.
- [35 — Создание и чтение Excel Table](issues/35-create-and-read-excel-table.md): native Table создаётся над данными и читается после round-trip.
- [36 — Изменение, totals и сортировка Excel Table](issues/36-edit-totals-and-sort-excel-table.md): TableSpec применяется атомарно, totals и стабильная сортировка поддержаны.
- [37 — Совместимость Pivot table и sortState](issues/37-preserve-pivot-tables-and-sort-state.md): Pivot parts и sortState сохраняются, cache обновляется для refresh.
- [38 — Template scalar rendering](issues/38-template-scalar-rendering.md): immutable Template рендерит typed scalars и interpolation в независимую Workbook.
- [39 — Template repeating rows](issues/39-template-repeating-rows.md): Template разворачивает row blocks, включая Link, и валидирует конфликтующие структуры.
- [40 — Публичные границы и compatibility verification](issues/40-public-limits-and-compatibility-verification.md): LoadLimits защищает Workbook open API, а ZIP/XML seam и desktop checklist фиксируют совместимость.
- [43 — WorkbookDefaults и форматы semantic values](issues/43-workbook-defaults.md): новая Workbook применяет настраиваемые semantic formats, включая time.
