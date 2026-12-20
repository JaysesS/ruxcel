# Автоматическая приёмка Excel Engine

## Локальная приёмка E54 для Ruxcel 0.1.0

Общая ревизия всех строк `1adccb854ad0b1d6b946b8865b9d318003d241a1`.
Linux x86_64, CPython 3.12.3, 3.13.7 и 3.14.0, по отдельному окружению
для wheel и sdist. **34 из 34** автоматизированных сценариев пройдены.
Ошибок 0, пропусков 0. Имена в таблице сверены с шестью протоколами
pytest JUnit, для Rust использован вывод cargo test. Проверялись значения и
ошибки публичного API, сохранение исходной книги, повторное открытие и
отдельный разбор частей ZIP/XML. Точная граница для каждого входа приведена
в последней колонке. [Сборки, команды,
хеши и ограничения](../preflight-0.1.0.md) общие для всех строк.

Эти результаты ограничены указанными средами. Проверка структуры и
повторное чтение не подтверждают пересчёт формул, refresh, визуальный вид
и открытие без восстановления в Excel. Владелец отдельно
[подтвердил ручную проверку](issues/46-desktop-excel-acceptance.md#answer).
Windows x86_64 и macOS arm64 остаются вне этого прогона. I8 не выполнялся.

| № | Сценарий и способ проверки | Проверено на установленных дистрибутивах | Результат и граница |
|---|---|---|---|
| 1 | Новая книга с явным Report, повтор имени | `test_workbook_creates_named_worksheet`, `test_add_worksheet_rejects_invalid_name_before_mutation` | Пройдено. Дубликат отклонён, исходный лист сохранён |
| 2 | Один XLSX в read и edit, правка Report и добавление листа | `test_workbook_opens_read_only_from_bytes`, `test_open_edit_add_worksheet_round_trip` | Пройдено. Read отклоняет изменения, edit сохраняет оба листа |
| 3 | Сохранение по пути, отказ записи и замены | `test_workbook_saves_to_path`, `test_workbook_save_preserves_target_on_write_failure`, `test_workbook_save_cleans_up_after_failed_replacement` | Пройдено. Прежняя цель цела, временных файлов нет. Открытие в Excel относится к E46 |
| 4 | Один набор bytes для чтения, правки и шаблона, парный path | `test_open_load_limits`, `test_open_unsupported_ooxml_warning` | Пройдено для трёх режимов Workbook. Лимиты потока отдельно |
| 5 | `to_bytes()` до и после commit, два сохранения и no-op | `test_workbook_serializes_to_bytes`, `test_worksheet_round_trips_empty_text_and_blanks`, `test_desktop_sales_report` | Пройдено. Совпадают значения и проверенные XML-свойства |
| 6 | Текст, числа, bool, ошибки, Link, Formula, семантические значения и стили | `test_worksheet_round_trips_full_direct_style_and_formula_cache`, `test_worksheet_writes_links_and_excel_errors`, `test_worksheet_round_trips_spreadsheet_text` | Пройдено для scalar. Типы и исключения перечислены ниже |
| 7 | Вызовы `write` без alias, с двумя, неизвестным или `blank=False` | `test_worksheet_writes_text`, `test_missing_values_require_one_known_alias_or_literal_blank_true` | Пройдено. TypeError, исходные Link и Style сохранены |
| 8 | Произвольные defaults, в том числе €0.00, и явный формат | `test_workbook_defaults_format_semantic_values`, `test_write_uses_semantic_format_only_when_style_format_is_unset`, `test_batch_dates_use_workbook_formats`, `test_batch_dates_keep_explicit_table_formats` | Пройдено для scalar и batch. Проверены форматы книги и приоритет явного кода при создании Table. Ограничения Template приведены ниже |
| 9 | UTC, Europe/Moscow и America/New_York, перенос через полночь | `test_dataframe_timestamp_uses_workbook_timezone`, `test_template_datetime_uses_workbook_timezone` | Пройдено. Scalar, matrix, pandas, Polars и Arrow дают один момент в часовом поясе книги. В Москве 22:00 UTC переходит в 01:00 следующего дня |
| 10 | Отсоединённый Style, `apply`, reset, UNSET, named styles | `test_style_apply_keeps_original_and_uses_recursive_patch_rules`, `test_range_applies_named_style_and_public_unset_patches`, `test_worksheet_missing_named_style_preserves_pending_style` | Пройдено. Исходный шрифт цел, reset снимает italic, цвет остаётся, неизвестное имя даёт KeyError |
| 11 | Font, Fill, Border, Alignment, number format, высота, ширина | `test_worksheet_round_trips_full_direct_style_and_formula_cache`, `test_invalid_style_properties_raise_value_error`, `test_worksheet_normalizes_and_preserves_source_style_colors`, `test_desktop_sales_report` | Пройдено. Проверены RGB, прямые свойства, ошибки значений и XML размеров |
| 12 | Merge и unmerge заполненной области | `test_worksheet_merges_and_unmerges_cells`, `test_open_edit_merge_removes_interior_xml_cells` | Пройдено. Сохраняется anchor, прежние значения внутри не восстанавливаются |
| 13 | Очистка одной ячейки внутри merge | `test_cell_and_worksheet_clear_remove_content_and_layout`, `test_merge_then_clear_removes_interior_hyperlinks` | Пройдено. Удалены значение, стиль и merge |
| 14 | Очистка листа с layout, Table и зависимым Pivot | `test_open_edit_clear_then_write_replaces_sheet_data_and_layout`, `test_clear_renamed_pivot_source_after_clearing_output`, `test_open_edit_clear_preserves_foreign_sheet_data` | Пройдено. Имя и сторонний sheetData остаются, источник на другом листе защищён до удаления вывода Pivot |
| 15 | Изменение списка, matrix, pandas, memoryview после вызова, пересечения fill | `test_worksheet_batch_writes_snapshot_values`, `test_matrix_and_dataframe_snapshot_before_read_or_commit`, `test_worksheet_writes_two_dimensional_memoryview`, `test_overlapping_fills_preserve_last_write_and_style`, `test_fill_preserves_formula_cache`, `test_batch_dates_respect_style_order` | Пройдено. Остаются исходные данные, последняя запись и относящийся к ней cache. Проверен порядок изменения стиля и записи дат |
| 16 | pandas, Polars, Arrow Table и RecordBatch, словарь, Decimal, null, пустые колонки | `test_worksheet_writes_arrow_pandas_and_polars_dataframes`, `test_arrow_record_batch_maps_dictionary_decimal_and_missing_values`, `test_empty_dataframe_writes_only_headers_and_requires_columns`, `test_worksheet_reports_missing_dataframe_extra` | Пройдено. Чай, 42.5, False, blank и headers сохранены. Отсутствие pyarrow моделируется. Даты и время см. в строках 8–9 |
| 17 | Matrix и DataFrame с парами Ada/2, Lin/1, `sort_by` по имени rank и индексу 2 | `test_table_sort_key_selects_rank`, `test_desktop_sales_report` | Пройдено. Во всех четырёх случаях в книге и после открытия получены Lin/1, Ada/2 с заголовками name, rank. В отчёте сортировка Amount по убыванию даёт 20, 10 |
| 18 | Path и bytes, пропуски, ограничение колонок, Link, поздняя ошибка, close | `test_scan_batches_preserves_gaps_and_link_metadata`, `test_scan_batches_closed_iterator`, `test_scan_batches_open_iterator_reports_late_error` | Пройдено для текущего API. Ошибка в A2 приходит на второй итерации. Закрытый поток не выдаёт новые строки, прежние доступны. Границы LoadLimits и преждевременный выход проверены отдельно ниже |
| 19 | Sales, явные headers и header_first_row, apply_spec, totals, удаление | `test_excel_table_round_trip`, `test_excel_table_writes_all_totals_functions`, `test_table_column_format_is_independent_of_direct_style`, `test_excel_table_name_reuse_keeps_old_handles_invalid`, `test_excel_acceptance_totals` | Пройдено при наличии body. Проверены стиль, формат колонок, пять функций итогов и недействительные старые ссылки. Итоги входят в dimension. Границы пустого body проверены ниже |
| 20 | Два равных ключа, Formula, Style и Link в строках, blank в конце | `test_excel_table_apply_spec_sorts_body_atomically`, `test_opened_table_sort_moves_direct_styles_with_formula_and_link`, `keeps_blanks_last_with_descending_keys` (Rust) | Пройдено. Порядок равных ключей сохранён, вместе со строкой переезжают ссылка и формула |
| 21 | Прочитанный sortState у Sales и при редактировании totals | `test_desktop_sales_report`, `test_table_totals_patch_prefixed_xml_preserves_sort_state` | Пройдено. В XML сохранены диапазон и направление. Применение фильтров вне v1 |
| 22 | Sales → Summary, переименование, удаление вывода и общий cache | `test_desktop_sales_report`, `test_open_edit_marks_pivot_cache_for_refresh`, `test_clear_pivot_keeps_shared_cache_until_last_output` | Пройдено. Проверены связи, источник, записи и refreshOnLoad. Обновление в Excel относится к E46 |
| 23 | `root.customer.name`, независимые результаты render и snapshot входной книги | `test_template_renders_scalar_placeholders`, `test_template_snapshots_batch_writes_and_styles` | Пройдено. Подставлено Ada, исходный шаблон не изменён |
| 24 | Одиночный placeholder с числом, датой и временем в root и item | `test_desktop_sales_report`, `test_template_missing_scalar_preserves_blank_and_formula_style`, `test_template_dates_keep_formats_in_repeated_rows`, `test_template_scalar_errors_name_source` | Пройдено. A2 = 50 типа NUMBER. С форматами книги дата и полночь сохраняют DATE и DATETIME. При отказе указана исходная ячейка. Приоритет явных форматов разобран ниже |
| 25 | Текст с двумя значениями, дата, bool и None | `test_template_interpolates_multiple_scalars`, `test_template_distinguishes_escaped_braces_from_text` | Пройдено. В тексте получены `2024-01-02 and TRUE`, пустая подстановка и буквальные скобки |
| 26 | Пропущенный ключ, лишний ключ, явный None, недопустимый блок | `test_template_renders_scalar_placeholders`, `test_template_missing_scalar_in_repeating_rows`, `test_template_repeats_rows`, `test_template_rejects_bad_markers` | Пройдено. Отсутствующий путь и пересечение merge отклонены, лишний ключ проигнорирован. Непарные, разноимённые, вложенные и пересекающиеся маркеры дают ValueError в обоих видах шаблона |
| 27 | От 0 до 4 элементов, группы строк со стилями и высотой | `test_template_repeats_rows`, `test_opened_template_repeats_rows_in_package`, `test_template_moves_row_heights`, `test_template_repeats_patched_styles_without_inheriting_markers`, `test_template_repeating_rows_update_sheet_dimension`, `test_template_repeats_implicit_styled_blank` | Пройдено. Маркеры исчезают, значения, ссылки и оформление повторяются. Границы листа учитывают и пустые оформленные ячейки |
| 28 | Formula с cache и `{{ root.link }}` с подписью из context | `test_template_opens_from_bytes_and_renders_formula_placeholders`, `test_template_renders_link_from_context`, `test_opened_template_repeats_rows_in_package` | Пройдено. В обоих видах шаблона Link сохраняет тип, URL, подпись Example и внешнюю связь после повторного чтения |
| 29 | Формула `=1+{{ root.amount }}`, amount=7, параметр опущен или `render_formulas=True` | `test_template_leaves_formula_placeholders_untouched_by_default`, `test_template_opens_from_bytes_and_renders_formula_placeholders`, `test_template_checks_references_after_substitution` | Пройдено. По умолчанию выражение не изменилось в compile и open_template_bytes, после открытия и в XML. При явном True получено `=1+7`, подстановка внутри строки Excel и ссылка на блок отклонены |
| 30 | Freeze и снятие, две проекции листа, вставка строк | `test_worksheet_serializes_layout_and_freeze_panes`, `test_worksheet_removes_freeze_panes`, `test_freeze_panes_preserves_other_workbook_view`, `test_desktop_insert_rows` | Пройдено. Состояние нужной панели читается после записи. Координаты после вставки требуют сверки с Excel |
| 31 | Маркеры chart, drawing, slicer, ActiveX и связанные с Workbook части connections, шесть вариантов открытия | `test_open_unsupported_ooxml_warning`, `test_connections_warning_requires_internal_workbook_relationship`, `test_edit_preserves_connections` | Пройдено. Одно UserWarning с именем операции, в том числе при сочетании объектов. Для slicer и ActiveX проверены только синтетические пути частей |
| 32 | Те же группы вложений и `warn_on_unsupported_artifacts=False` | `test_open_unsupported_ooxml_warning` | Пройдено. Предупреждений нет, ячейка Original прочитана. Сохранение неподдерживаемых объектов не гарантировано |
| 33 | Строковое значение и typed accessors, разреженный лист, пустая ячейка без адреса | `test_worksheet_writes_number`, `test_worksheet_writes_links_and_excel_errors`, `test_open_sparse_worksheet_round_trip`, `test_formula_groups_reject_partial_array_and_spill_changes`, `test_read_implicit_styled_blank` | Пройдено для значений и TypeError. Пустая C2 сохраняет Style. Момент внутренней загрузки метаданных публичная проверка не наблюдает |
| 34 | Новый файл, исходный calcPr отсутствует или отключён, edit и render | `test_new_workbook_requests_recalculation`, `test_no_op_preserves_recalculation_settings`, `test_value_edit_requests_recalculation`, `test_render_requests_recalculation` | Пройдено. При изменении запрошен пересчёт, cache сохранён. Фактический результат проверяет E46 |

## Входы для desktop Excel

На проверяемом wheel по [команде подготовки](desktop-excel-checklist.md#подготовка-комплекта)
прошли 12 тестов. К 13 книгам отчётов, итогов и вставок добавлены две
[книги с пустыми таблицами](desktop-excel-checklist.md#исходные-таблицы-без-строк-данных),
два [примера исходных значений](desktop-excel-checklist.md#текст-и-логические-значения)
и шесть [контролей ZIP](desktop-excel-checklist.md#малые-образцы-zip64).
В 23 файлах проверены 311 XML-частей, CRC, отсутствие дублей, content types,
цели связей и чтение из path и bytes. В обоих режимах openpyxl 3.1.5
проверены опорные значения и формулы. Файлы, хеши и [форма результатов](desktop-excel-results.txt)
переданы в [E46](issues/46-desktop-excel-acceptance.md#answer).
