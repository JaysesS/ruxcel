# Автоматическая приёмка Excel Engine

Подготовительная проверка [E50](issues/50-code-acceptance.md) на
установленном Ruxcel 0.1.0 из `0cd0a32`, CPython 3.14.0.
[Установленный API](../../../tests/e2e/installed/workbook.py) прошёл
2 155 проверок без пропусков. **Приёмка открыта.** Замечания ревью B86
и вопросы владельцу перечислены ниже.

Для воспроизведения команд этой матрицы и [Answer](issues/50-code-acceptance.md#answer)
нужна среда `target/ruxcel-check` с установленным пакетом из проверяемой
ревизии, extras `arrow`, `pandas` и `polars`, а также pytest и NumPy.
Для статических проверок нужны mypy и pre-commit из
[dev-зависимостей](../../../pyproject.toml). Сама среда в Git не входит.

Номера строк соответствуют [User Stories](spec.md#user-stories). В колонке
проверок указаны имена тестов без префикса `test_`. «Пройдено» относится
к указанным примерам и проверкам на этой сборке. Ссылки на задачи по номеру
есть в [карте Engine](map.md) (E) и [карте исправлений](../bug-fixes/map.md) (B).
Полное сопоставление сценариев по режимам задаёт
[матрица scope](spec.md#матрица-scope-и-приёмки).

## Workbook, Cell, Style, layout и Range

[Режимы Workbook](spec.md#модель-состояний-workbook) ·
[Ячейки и стили](spec.md#workbook-и-ячейки) ·
[Range](spec.md#range-и-массовая-запись)

| № | Сценарий и fixture | Проверка | Результат и граница | Задачи |
|---|---|---|---|---|
| 1 | Новая книга с явным Report, повтор имени | `workbook_creates_named_worksheet`, `add_worksheet_rejects_invalid_name_before_mutation` | Пройдено. Дубликат отклонён, исходный лист сохранён | E03–04 |
| 2 | Один XLSX в read и edit, правка Report и добавление листа | `workbook_opens_read_only_from_bytes`, `open_edit_add_worksheet_round_trip` | Пройдено. Read отклоняет изменения, edit сохраняет оба листа | E07–09, B33 |
| 3 | Сохранение по пути, отказ записи и замены | `workbook_saves_to_path`, `workbook_save_preserves_target_on_write_failure`, `workbook_save_cleans_up_after_failed_replacement` | Пройдено. Прежняя цель цела, временных файлов нет. Открытие в Excel ожидает E46 | E06, B34 |
| 4 | Один набор bytes для чтения, правки и шаблона, парный path | `open_load_limits`, `open_unsupported_ooxml_warning` | Пройдено для трёх режимов Workbook. Лимиты потока отдельно | E07–08, B73 |
| 5 | `to_bytes()` до и после commit, два сохранения и no-op | `workbook_serializes_to_bytes`, `worksheet_round_trips_empty_text_and_blanks`, `desktop_sales_report` | Пройдено. Совпадают значения и проверенные XML-свойства | E05, B42 |
| 6 | Текст, числа, bool, ошибки, Link, Formula, семантические значения и стили | `worksheet_round_trips_full_direct_style_and_formula_cache`, `worksheet_writes_links_and_excel_errors`, `worksheet_round_trips_spreadsheet_text` | Пройдено для scalar. Типы и исключения перечислены ниже | E12–20, B41, B55, B63, B70–71 |
| 7 | Вызовы `write` без alias, с двумя, неизвестным или `blank=False` | `worksheet_writes_text`, `missing_values_require_one_known_alias_or_literal_blank_true` | Пройдено. TypeError, исходные Link и Style сохранены | B62, B69 |
| 8 | Произвольные defaults, в том числе €0.00, и явный формат | `workbook_defaults_format_semantic_values`, `write_uses_semantic_format_only_when_style_format_is_unset`, `batch_dates_use_workbook_formats`, `batch_dates_keep_explicit_table_formats` | Пройдено для scalar и batch. Проверены форматы книги и приоритет явного кода при создании Table. Ограничения Template приведены ниже | E43, B86 |
| 9 | UTC, Europe/Moscow и America/New_York, перенос через полночь | `dataframe_timestamp_uses_workbook_timezone`, `template_datetime_uses_workbook_timezone` | Пройдено. Scalar, matrix, pandas, Polars и Arrow дают один момент в часовом поясе книги. В Москве 22:00 UTC переходит в 01:00 следующего дня | E18, B84, B86 |
| 10 | Отсоединённый Style, `apply`, reset, UNSET, named styles | `style_apply_keeps_original_and_uses_recursive_patch_rules`, `range_applies_named_style_and_public_unset_patches`, `worksheet_missing_named_style_preserves_pending_style` | Пройдено. Исходный шрифт цел, reset снимает italic, цвет остаётся, неизвестное имя даёт KeyError | E23–24, B40, B61 |
| 11 | Font, Fill, Border, Alignment, number format, высота, ширина | `worksheet_round_trips_full_direct_style_and_formula_cache`, `invalid_style_properties_raise_value_error`, `worksheet_normalizes_and_preserves_source_style_colors`, `desktop_sales_report` | Пройдено. Проверены RGB, прямые свойства, ошибки значений и XML размеров | E23, E25, B49 |
| 12 | Merge и unmerge заполненной области | `worksheet_merges_and_unmerges_cells`, `open_edit_merge_removes_interior_xml_cells` | Пройдено. Сохраняется anchor, прежние значения внутри не восстанавливаются | E26 |
| 13 | Очистка одной ячейки внутри merge | `cell_and_worksheet_clear_remove_content_and_layout`, `merge_then_clear_removes_interior_hyperlinks` | Пройдено. Удалены значение, стиль и merge | E27 |
| 14 | Очистка листа с layout, Table и зависимым Pivot | `open_edit_clear_then_write_replaces_sheet_data_and_layout`, `clear_renamed_pivot_source_after_clearing_output` | Пройдено. Имя остаётся, источник на другом листе защищён до удаления вывода Pivot | E27, B45, B82 |
| 30 | Freeze и снятие, две проекции листа | `worksheet_serializes_layout_and_freeze_panes`, `worksheet_removes_freeze_panes`, `freeze_panes_preserves_other_workbook_view` | Пройдено. Состояние нужной панели читается после записи. Вставка отдельно в E46 | E25, B48, B66 |
| 33 | Строковое значение и typed accessors, разреженный лист | `worksheet_writes_number`, `worksheet_writes_links_and_excel_errors`, `open_sparse_worksheet_round_trip`, `formula_groups_reject_partial_array_and_spill_changes` | Пройдено для значений и TypeError. Момент внутренней загрузки метаданных публичная проверка не наблюдает | E15, E33, B56, B67 |
| 34 | Новый файл, исходный calcPr отсутствует или отключён, edit и render | `new_workbook_requests_recalculation`, `no_op_preserves_recalculation_settings`, `value_edit_requests_recalculation`, `render_requests_recalculation` | Пройдено. При изменении запрошен пересчёт, cache сохранён. Фактический результат проверяет E46 | B77 |

## Batch, DataFrame, Arrow, buffer и streaming

[Batch](spec.md#range-и-массовая-запись) ·
[Адаптеры](spec.md#dataframe-adapters) · [Поток](spec.md#streaming-row-batches)

| № | Сценарий и fixture | Проверка | Результат и граница | Задачи |
|---|---|---|---|---|
| 15 | Изменение списка, matrix, pandas, memoryview после вызова, пересечения fill | `worksheet_batch_writes_snapshot_values`, `matrix_and_dataframe_snapshot_before_read_or_commit`, `worksheet_writes_two_dimensional_memoryview`, `overlapping_fills_preserve_last_write_and_style`, `fill_preserves_formula_cache`, `batch_dates_respect_style_order` | Пройдено. Остаются исходные данные, последняя запись и относящийся к ней cache. Проверен порядок изменения стиля и записи дат | E28–30, B28, B75, B86 |
| 16 | pandas, Polars, Arrow Table и RecordBatch, словарь, Decimal, null, пустые колонки | `worksheet_writes_arrow_pandas_and_polars_dataframes`, `arrow_record_batch_maps_dictionary_decimal_and_missing_values`, `empty_dataframe_writes_only_headers_and_requires_columns`, `worksheet_reports_missing_dataframe_extra` | Пройдено. Чай, 42.5, False, blank и headers сохранены. Отсутствие pyarrow моделируется. Даты и время см. в строках 8–9 | E31, B53, B84, B86 |
| 17 | Matrix и DataFrame с парами Ada/2, Lin/1, `sort_by` по имени rank и индексу 2 | `table_sort_key_selects_rank`, `desktop_sales_report` | Пройдено. Во всех четырёх случаях в книге и после открытия получены Lin/1, Ada/2 с заголовками name, rank. В отчёте сортировка Amount по убыванию даёт 20, 10 | E31, E47 |
| 18 | Path и bytes, пропуски, ограничение колонок, Link, поздняя ошибка, close | `scan_batches_preserves_gaps_and_link_metadata`, `scan_batches_closed_iterator`, `scan_batches_open_iterator_reports_late_error` | Пройдено для текущего API. Ошибка в A2 приходит на второй итерации. Закрытый поток не выдаёт новые строки, прежние доступны. LoadLimits потока отсутствуют | E32, E48–49, B74 |

## Table, Pivot и sortState

[Excel Table](spec.md#excel-table) · [Pivot](../../adr/0003-pivot-dependency-rules.md)

| № | Сценарий и fixture | Проверка | Результат и граница | Задачи |
|---|---|---|---|---|
| 19 | Sales, явные headers и header_first_row, apply_spec, totals, удаление | `excel_table_round_trip`, `excel_table_writes_all_totals_functions`, `table_column_format_is_independent_of_direct_style`, `excel_table_name_reuse_keeps_old_handles_invalid` | Пройдено при наличии body. Стиль, формат колонок, пять функций итогов и недействительные старые ссылки проверены. Нет решения для пустого body | E35–36, B27, B39, B47, B53, B64 |
| 20 | Два равных ключа, Formula, Style и Link в строках, blank в конце | `excel_table_apply_spec_sorts_body_atomically`, `opened_table_sort_moves_direct_styles_with_formula_and_link`, domain `keeps_blanks_last_with_descending_keys` | Пройдено. Порядок равных ключей сохранён, вместе со строкой переезжают ссылка и формула | E36, B35, B52 |
| 21 | Прочитанный sortState у Sales и при редактировании totals | `desktop_sales_report`, `table_totals_patch_prefixed_xml_preserves_sort_state` | Пройдено. В XML сохранены диапазон и направление. Применение фильтров вне v1 | E37, B47 |
| 22 | Sales → Summary, переименование, удаление вывода и общий cache | `desktop_sales_report`, `open_edit_marks_pivot_cache_for_refresh`, `clear_pivot_keeps_shared_cache_until_last_output` | Пройдено. Проверены связи, источник, записи и refreshOnLoad. Обновление в Excel ожидает E46 | E37, B45, B82–83 |

## Template, conditional formatting и неподдерживаемые объекты

[Template](spec.md#template) · [Правила сохранения](spec.md#implementation-decisions)

| № | Сценарий и fixture | Проверка | Результат и граница | Задачи |
|---|---|---|---|---|
| 23 | `root.customer.name`, независимые результаты render и snapshot входной книги | `template_renders_scalar_placeholders`, `template_snapshots_batch_writes_and_styles` | Пройдено. Подставлено Ada, исходный шаблон не изменён | E38, B29 |
| 24 | Одиночный placeholder с числом, датой и временем в root и item | `desktop_sales_report`, `template_missing_scalar_preserves_blank_and_formula_style`, `template_dates_keep_formats_in_repeated_rows` | Частично. A2 = 50 типа NUMBER. В обоих видах шаблона дата и полночь с форматами книги сохраняют DATE и DATETIME. В B86 остаются явные форматы и диагностика отказа | E38, B68, B86 |
| 25 | Текст с двумя значениями, дата, bool и None | `template_interpolates_multiple_scalars`, `template_distinguishes_escaped_braces_from_text` | Пройдено. В тексте получены `2024-01-02 and TRUE`, пустая подстановка и буквальные скобки | E38, B68 |
| 26 | Пропущенный ключ, лишний ключ, явный None, недопустимый блок | `template_renders_scalar_placeholders`, `template_missing_scalar_in_repeating_rows`, `template_repeats_rows`, `template_rejects_bad_markers` | Пройдено. Отсутствующий путь и пересечение merge отклонены, лишний ключ проигнорирован. Непарные, разноимённые, вложенные и пересекающиеся маркеры дают ValueError в обоих видах шаблона | E38–39 |
| 27 | 0, 1 и 2 элемента, группы строк со стилями и высотой | `template_repeats_rows`, `opened_template_repeats_rows_in_package`, `template_moves_row_heights`, `template_repeats_patched_styles_without_inheriting_markers` | Пройдено. Маркеры исчезают, значения, ссылки и оформление повторяются | E39, B50, B58 |
| 28 | Formula с cache и `{{ root.link }}` с подписью из context | `template_opens_from_bytes_and_renders_formula_placeholders`, `template_renders_link_from_context`, `opened_template_repeats_rows_in_package` | Пройдено. В обоих видах шаблона Link сохраняет тип, URL, подпись Example и внешнюю связь после повторного чтения | E38–39, B63 |
| 29 | Формула `=1+{{ root.amount }}`, amount=7, параметр опущен или `render_formulas=True` | `template_leaves_formula_placeholders_untouched_by_default`, `template_opens_from_bytes_and_renders_formula_placeholders`, `template_checks_references_after_substitution` | Пройдено. По умолчанию выражение не изменилось в compile и open_template_bytes, после открытия и в XML. При явном True получено `=1+7`, подстановка внутри строки Excel и ссылка на блок отклонены | E38–39, B32, B81 |
| 31 | Маркеры chart, drawing, slicer, ActiveX и связанные с Workbook части connections, шесть вариантов открытия | `open_unsupported_ooxml_warning`, `connections_warning_requires_internal_workbook_relationship`, `edit_preserves_connections` | Пройдено. Одно UserWarning с именем операции, в том числе при сочетании объектов. Для slicer и ActiveX проверены только синтетические пути частей | E22, B78, B85 |
| 32 | Те же группы вложений и `warn_on_unsupported_artifacts=False` | `open_unsupported_ooxml_warning` | Пройдено. Предупреждений нет, ячейка Original прочитана. Сохранение неподдерживаемых объектов не гарантировано | E22, B78, B85 |
| Scope | Условное форматирование A2:A3 при no-op, edit и render | `desktop_sales_report`, `shared_formula_reads_only_sheet_data_cells` | Пройдено. Сохранились приоритет, пороги и цвета шкалы, а также формула x14 в отдельном примере. Публичного API правил в v1 нет | E40, E46 |

## Типы, границы и диагностика

Ожидания заданы [контрактом](spec.md#implementation-decisions) до подготовки
сравнительных данных. По [Testing Decisions](spec.md#testing-decisions)
проверяются состояние Python и структура XLSX.

| Вход и ожидание | Проверка | Результат |
|---|---|---|
| `None`, NA, NaT, `blank=True` → EMPTY со стилем. `""` → TEXT, у обоих raw `""` | `nullable_alias_preserves_style_when_writing_blank`, `worksheet_round_trips_empty_text_and_blanks` | Пройдено для scalar и matrix с None и пустой строкой до commit, после, при повторном сохранении, no-op, чтении и scan. NA и NaT проверены отдельно |
| `date(1904, 1, 2)` → DATE, полночь того же дня → DATETIME при распознаваемом формате | `midnight_formats_round_trip`, `opened_workbook_preserves_date_1904`, `batch_dates_use_workbook_formats` | Пройдено для scalar и batch, включая DataFrame. Serial 1463 и 1 соответственно системам 1900 и 1904. В обеих различие задаёт формат |
| Serial 60 системы 1900, время без даты, duration, выход за границу даты → NUMBER | `number_formats_keep_raw_serial`, `scan_batches_reads_date_systems`, `out_of_range_date_serial_is_number` | Пройдено. Не создаётся фиктивная дата, исходный формат serial 60 сохранён |
| Cache Formula отсутствует или содержит пустой текст, число, bool, ExcelError | `write_preserves_formula_cache`, `fill_preserves_formula_cache`, `scan_batches_distinguishes_empty_formula_cache` | Пройдено. Cell возвращает типизированный cache, BatchCell — текст и отдельное наличие. Пересчёт не выполняется |
| Числа свыше 15 значащих цифр, NaN, infinity, неверные адрес, диапазон и форма matrix | `nonfinite_numbers_or_excess_precision_leave_cells_unchanged`, `worksheet_reports_invalid_coordinates`, `worksheet_reports_non_string_coordinates` | Пройдено. Отказ до частичной записи с операцией и доступными координатами (B59, B69, B76) |
| Неверные имена листа, Table с именем A1 или длиннее 255 символов, дубли заголовков | `add_worksheet_rejects_invalid_name_before_mutation`, `invalid_table_name_preserves_workbook`, `table_name_boundaries`, `excel_table_rejects_invalid_headers_before_writing` | Пройдено. Сохранены исходные данные и handles, 255 символов допустимы (B51, B80) |
| Formula длиной 8192 символа без начального `=` допустима, 8193 отклоняется | `write_formula_length_before_replacing_cell`, `stored_formula_length_includes_writer_prefixes`, `shifted_formula_length_before_row_insertion`, `table_formula_length_after_header_escaping` | Пройдено. Проверены Unicode, длина после преобразования, отсутствие частичной замены и сохранение исходного cache (B79, B81) |
| Ошибка типа, значения и I/O при сохранении | `workbook_save_rejects_wrong_path_type`, `workbook_save_invalid_cell_preserves_target`, `workbook_save_missing_parent` | Пройдено. TypeError, ValueError и OSError соответственно с именем операции (B34) |
| Четыре LoadLimits, граница, превышение и запрещённые значения | `open_load_limits`, `load_limits_reject_invalid_integer`, `load_limits_keep_default_ratio_and_xml_depth` | Пройдено для path и bytes, read/edit/template. На превышении OSError. Точные значения и контроль чтения пути в [E49](issues/49-enforce-streaming-limits.md#answer) |

### Незакрытые вопросы и воспроизведения

- [E48, Q1–Q2](issues/48-streaming-load-contract.md) ожидает решения
  о сигнатуре и моменте отказа в `scan_batches`. Поток пока не применяет
  LoadLimits. В [E49](issues/49-enforce-streaming-limits.md#answer)
  строка из 32 767 букв `a` в A1 превышает стандартный ratio 100.
  Workbook отклоняет книгу. По отдельному контролю E49 поток выдаёт A1.
  [Q5](issues/49-enforce-streaming-limits.md#q5-позиционные-аргументы-loadlimits)
  касается позиционных аргументов LoadLimits, которые runtime принимает,
  а stub отклоняет.
- [B53, Q3](../bug-fixes/issues/53-table-without-body.md) ожидает решения
  для Table без body. Тест пустого DataFrame без Table его не определяет.
  Выход за границы классического ZIP остаётся вопросом
  [B57, Q4](../bug-fixes/issues/57-range-style-materialization.md).
  На больших данных эта граница не проверялась.
- [Q6](issues/50-code-acceptance.md#q6-неоднозначные-значения-исходных-ячеек)
  касается двух форм исходного XML из контрольных наблюдений ниже.

### Повторная проверка B84–B86

На `15f43f1` вне первого прогона из 1 998 тестов обнаружены три
расхождения. На `0cd0a32` их исходные примеры покрыты автоматическими
проверками.

- [B84](../bug-fixes/issues/84-dataframe-timestamp-timezone.md).
  Arrow оставлял 2026-01-01 22:00 UTC при timezone `Europe/Moscow`.
  Теперь получено 2026-01-02 01:00, как у scalar и matrix.
- [B85](../bug-fixes/issues/85-external-connections-warning.md).
  Раньше связь Workbook с `xl/connections.xml` не вызывала предупреждения.
  Теперь предупреждение есть и для стандартного пути, и для нестандартного
  внутреннего Target. В проверенном edit сохраняются связи и содержимое.
- [B86](../bug-fixes/issues/86-batch-date-formats.md). Ранее после batch
  в открытой книге и подстановки даты и полуночи в открытом Template
  получался NUMBER с General. Batch в новой книге пропускал defaults дат.
  Для этих примеров теперь подтверждены DATE, DATETIME и форматы.
  По замечаниям ревью ещё требуют доработки явный General в
  `TableSpec.column_formats` при подстановке, сохранение исходных
  ненулевых `numFmtId` и контекст ошибки числовой подстановки.

### Контрольные наблюдения

- B56, B65, B71. В `scan_batches_ignores_extension_text_in_shared_formula_and_number`
  посторонний текст XML больше не мешает чтению. До и после правки C1
  сохраняются `=LOG10(C1)`, cache 0, число 7 и `=LOG10(C2)`. Проверены
  read, edit, повторное открытие и исходный поток.
- В строке с `t="s"` для `0012`, `t="b"` для 0 и 1, `t="str"` с `f`
  для строкового cache `0012` результаты read, edit, render и scan совпали.
  После замены XML на `t="str"` с `v=0012` без `f` первые три пути дают
  NUMBER 12, поток — TEXT `0012`. При `t="b"` с буквальным `v=false`
  все четыре дают True. Для этих двух входных форм нет отдельного
  согласованного правила. Их результаты не закреплены как ожидаемые.
- При согласованной замене имени ZIP, Target и Override на `sharedStrings.XML`
  прочитано `0012`. При `sharedStrings.dat` получен отказ для Report!A1
  с `shared string index out of range`, OSError при открытии и ValueError
  на итерации. Произвольный путь SST не обещан. В B82 смешанный регистр
  файлов .rels проверен для Worksheet, Pivot и caches. Для
  `xl/_rels/workbook.xml.rels` нужен исходный регистр.
- B47. При добавлении `sum` к Sales A1:A2 оба сохранения дают Table A1:A3
  и `=SUBTOTAL(109,[Amount])` в A3. XML `dimension` у writer равен A1:A3,
  у patcher и результата открытого Template остаётся A1:A2. Проверяемый
  контракт размеров задаёт высоты и ширины. Видимость итогов в Excel
  требует ручного контроля.
- B72, B82, B83. `relationship_namespace_preserves_link_and_table`
  проверяет буквальные и числовые ссылки XML в URI. По контролю координатора
  `ExcelTable.delete` удаляет внутренние связи этого листа на ту же часть
  Table, включая `urn:vendor/table`, сохраняя внешние и другие цели.
  После `Worksheet.clear` со сторонней связью на удалённую часть Table
  или Pivot сериализация отклоняется. Это граница best-effort для чужих
  объектов.

## Входы для desktop Excel

Следующая команда создаёт новый каталог внутри `target/` и десять XLSX.
Сохранены воспроизводимые построители `_desktop_report`, `_desktop_pivot`
и `_desktop_insertion_source` в [тестах](../../../tests/e2e/installed/workbook.py).
Это синтетические входы. Прогон Windows 11 и desktop Excel и эталонная
сверка остаются в [E46](issues/46-desktop-excel-acceptance.md) и
[чек-листе](desktop-excel-checklist.md).

```bash
fixtures="$(mktemp -d target/excel-46-XXXXXXXX)" &&
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k test_desktop_ --basetemp="$fixtures" &&
find "$fixtures" -type f -name '*.xlsx' | sort
```

`desktop_sales_report` проверяет каждый результат через `save`, затем
`to_bytes` того же объекта и повторное открытие обоих. Независимый разбор
ZIP/XML сверяет обязательные части и их MIME, цепочки отношений и ID от
корня до листов, Sales, Pivot, определения cache и записей, отсутствие
висячих внутренних целей, `calcPr`, выражение и cache, merge, ширину,
шкалу цветов и sortState. В `created.xlsx` нет Pivot и условных правил.
В остальных отчётах они добавлены во входной XLSX. На диске остаются 30
в cache и Summary до фактического пересчёта и обновления.

| Книга | Report!A2:A3 | Ожидается после пересчёта в C2 | После refresh Summary!A2 |
|---|---|---|---|
| `created.xlsx` | 20, 10 | 30 | 30, обычное значение |
| `noop.xlsx` | 20, 10 | 30 | 30 |
| `edited.xlsx` | 40, 10 | 50 | 50 |
| `rendered.xlsx` | 50, 10 | 60 | 60 |

Проверить открытие без repair, Table Sales A1:A3, формат `0.00`, заголовок
C1:D1, высоту 24 и закрепление первой строки. В трёх книгах с Pivot
проверить источник Sales и шкалу от красного (10) до зелёного (40).

`desktop_insert_rows` сохраняет пары `before-insert-N.xlsx` и
`after-insert-N.xlsx`. При сохранении в файл и повторно в bytes тест
проверяет неизменность значений 10, 20, 30 в столбце B, пустую вставленную
ячейку, merge, адрес и цель ссылки, `topLeftCell` и диапазон SUM.
В чистой копии первого файла вставить целую
строку перед N на листе Sales Data. Сравнить с парным результатом Ruxcel.
Формула Summary!A1 суммирует указанный абсолютный диапазон на Sales Data,
ожидается 60. Следующие координаты — наблюдения Ruxcel до сверки с Excel.

| N | Исходный merge | Merge после | Hyperlink после | Верхняя левая видимая ячейка после | Диапазон SUM после |
|---|---|---|---|---|---|
| 1 | C3:C5 | C4:C6 | D4:D6 | B7 | `$B$4:$B$6` |
| 4 | нет | нет | D3:D6 | B7 | `$B$3:$B$6` |
| 7 | C3:C5 | C3:C5 | D3:D5 | B6 | `$B$3:$B$5` |

Для вставки **внутри merge** отдельно взять `before-insert-1.xlsx` и
вставить перед строкой 4. На этой сборке `insert_rows(4)` возвращает
ValueError о пересечении merge. Парная книга для N=4 намеренно не содержит
merge и позволяет проверить hyperlink и freeze panes независимо. Источник
нормативного поведения здесь — desktop Excel, итог фиксирует [E34](issues/34-insert-rows-with-formula-updates.md).
