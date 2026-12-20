# Автоматическая приёмка Excel Engine

## Повторная приёмка E54 для цели 0.0.1

Общая ревизия всех строк `1adccb854ad0b1d6b946b8865b9d318003d241a1`. Реальная версия 0.1.0.
Linux x86_64, CPython 3.12.3, 3.13.7 и 3.14.0, по отдельному окружению
для wheel и sdist. **34 из 34** автоматизированных сценариев пройдены.
Ошибок 0, пропусков 0. Имена в таблице сверены с шестью протоколами
pytest JUnit, для Rust использован вывод cargo test. Проверялись значения и
ошибки публичного API, сохранение исходной книги, повторное открытие и
отдельный разбор частей ZIP/XML. Точная граница для каждого входа приведена
в последней колонке и в подробных таблицах ниже. [Сборки, команды,
хеши и ограничения](../preflight-0.0.1.md) общие для всех строк.

Эти результаты ограничены указанными средами. Проверка структуры и
повторное чтение не подтверждают пересчёт формул, refresh, визуальный вид
и открытие без восстановления в Excel. Они требуют протокола E46.
Windows x86_64 и macOS arm64 остаются вне этого прогона. I8 не выполнялся.

| № | Сценарий и способ проверки | Проверено на установленных дистрибутивах | Результат и граница |
|---|---|---|---|
| 1 | Новая книга с явным Report, повтор имени | `test_workbook_creates_named_worksheet`, `test_add_worksheet_rejects_invalid_name_before_mutation` | Пройдено. Дубликат отклонён, исходный лист сохранён |
| 2 | Один XLSX в read и edit, правка Report и добавление листа | `test_workbook_opens_read_only_from_bytes`, `test_open_edit_add_worksheet_round_trip` | Пройдено. Read отклоняет изменения, edit сохраняет оба листа |
| 3 | Сохранение по пути, отказ записи и замены | `test_workbook_saves_to_path`, `test_workbook_save_preserves_target_on_write_failure`, `test_workbook_save_cleans_up_after_failed_replacement` | Пройдено. Прежняя цель цела, временных файлов нет. Открытие в Excel ожидает E46 |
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
| 22 | Sales → Summary, переименование, удаление вывода и общий cache | `test_desktop_sales_report`, `test_open_edit_marks_pivot_cache_for_refresh`, `test_clear_pivot_keeps_shared_cache_until_last_output` | Пройдено. Проверены связи, источник, записи и refreshOnLoad. Обновление в Excel ожидает E46 |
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

## Предыдущие проверки

**Совместная сборка 73d0f95c9654 от 19 декабря 2026 года.**
На установленном Linux wheel CPython 3.14.0 и на отдельной установке
из sdist пройдены все 34 сценария в составе 2 913 E2E на каждой установке.
Добавлены проверки сохранения сжатых частей, дописывания строк,
владения архивом и потокового чтения из исходного файла. Проверены
[перезаписанная формула](../bug-fixes/issues/111-template-overwritten-sorted-formula.md#answer)
и [повтор после прерванного чтения](../bug-fixes/issues/112-deflate-interrupted-read.md#answer).
Итоги по другим версиям Python и ограничения указаны в [E41](issues/41-prepare-pypi-release.md#answer).
Проверка в настольном Excel отложена.

**Автоматическая приёмка [E50](issues/50-code-acceptance.md#answer) пройдена.**
2026-12-18, рабочая сборка `4f8a69497911` поверх `e92abdc`, Linux x86_64,
CPython 3.14.0. Сверены все 34 сценария. Пройдены полные проверки обеих
чистых установок из wheel и sdist, отдельно 2 888 E2E без пропусков.
Проверены [решения L1–L6.8](#незакрытые-вопросы-и-воспроизведения).
[Комплект E46](issues/46-desktop-excel-acceptance.md#answer) из 23 книг
ожидает проверки в Microsoft Excel на Windows 11. Поведение Excel,
пересчёт и обновление сводных таблиц автоматически не подтверждены.

19 декабря на том же wheel прошли 436 проверок
[E34](issues/34-insert-rows-with-formula-updates.md#answer). Включены четыре
новых случая `insert_rows_inside_table_preserves_data_and_dependent_formula`.
Отказ внутри Table сохраняет диапазон, данные и зависимую формулу в памяти
и при повторном открытии. Проверка Pivot output охватывает повторную вставку.

[E40](issues/40-public-limits-and-compatibility-verification.md#answer)
свела результаты 19 декабря. На том же wheel прошли 2 892 E2E без пропусков.
В [E51](issues/51-release-baselines.md#answer) проверены 40 комбинаций I1–I3,
включая типы и snapshot WriteBlock, ранний выход и полный проход с metadata
и без, пропуски, ссылку T1, ZIP/XML и переоткрытие bytes. Результаты всех 240
процессов и условия проверки доступны в [сводке](../../../benchmarks/results/e51-4f8a6949-v1/summary.md).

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

## Повторная проверка после интеграции

Ниже приведена история предыдущих сборок. На `cfb7bf1` проверены все 34 сценария ниже. Через установленный пакет прошли
2 695 проверок без пропусков. Пройдены и оба запуска с чистой установкой
из wheel и sdist с extras. [Результаты общей проверки](issues/50-code-acceptance.md#общая-проверка-после-интеграции)
на той ревизии оставляли открытыми вопросы владельцу и ручную приёмку.

На `be98c36` прошли 2 268 проверок, включая 14 проверок [B88](../bug-fixes/issues/88-implicit-blank-style.md).
Повторены запись в пустую ячейку с атрибутами, проверка границ листа,
запись до компиляции и после повторов, очистка и сортировка без возврата
старого XML-значения. Дополнительные примеры после независимого ревью
приведены в таблице. В колонке «Сценарии» указаны номера из основной матрицы.

| Задача | Сценарии | Примеры проверок | Результат |
|---|---|---|---|
| [B69](../bug-fixes/issues/69-scalar-numeric-errors.md) | 16 | `dataframe_numeric_error_includes_destination_without_partial_writes`, `pandas_numeric_values_and_missing_cells_round_trip` | Числа Arrow с недопустимой точностью и бесконечность дают ошибку с координатой до записи |
| [B84](../bug-fixes/issues/84-dataframe-timestamp-timezone.md) | 9, 16 | `dataframe_timestamp_outside_source_year_range_is_atomic`, `pandas_mixed_timestamp_scalar_keeps_python_datetime_zone` | Локальный год 0 или 10000 в исходном часовом поясе не допускается, даже когда год UTC допустим |
| [B89](../bug-fixes/issues/89-table-insert-formula-groups.md) | 19 | `open_edit_insert_rows_preserves_dependent_array_formula`, `add_table_reports_array_without_range` | Сдвиг при вставке заголовков сохраняет массив и защиту ячеек на другом листе |
| [B90](../bug-fixes/issues/90-merge-formula-groups.md) | 12 | `merge_materializes_surviving_shared_formula`, `merge_validates_only_surviving_shared_formula_lengths` | После удаления участника группы остальные формулы и их ссылки сохранены. Частичное удаление массива запрещено |
| [B91](../bug-fixes/issues/91-template-table-range.md) | 19, 27 | `template_moves_table_with_repeating_rows`, `template_rejects_table_inside_repeating_rows` | Таблица и существующий фильтр следуют за блоками строк, итоги не попадают в фильтр |
| [B92](../bug-fixes/issues/92-template-table-protected-rows.md) | 19, 23–25 | `template_rejects_table_header_substitution`, `template_renders_first_body_row_without_table_header` | Подстановка в заголовок или итог Table отклоняется. Подстановка в тело остаётся доступной |
| [B93](../bug-fixes/issues/93-table-grouped-hyperlinks.md) | 19, 20 | `table_sort_rejects_grouped_link_key_atomically`, `table_sort_without_body_preserves_grouped_link` | Сортировка переносит гиперссылки вместе с данными, удаление не затрагивает соседей |
| [B94](../bug-fixes/issues/94-table-formula-groups.md) | 19, 20 | `table_materializes_shared_formula_across_edge`, `insert_rows_rejects_oversized_shared_formula_outside_table` | Сортировка и удаление сохраняют формулы вне таблицы, защищённые диапазоны проверяются до записи |
| [B95](../bug-fixes/issues/95-external-link-xml.md) | 6, 15 | `invalid_external_link_preserves_cells` | Недопустимый в XML символ в адресе или фрагменте внешней ссылки приводит к отказу до записи |
| [B96](../bug-fixes/issues/96-internal-link-origin.md) | 27, 28 | `template_repeats_internal_link_without_hash`, `table_sort_distinguishes_internal_and_external_links_with_same_url` | После копирования внутренняя ссылка без начального знака решётки не создаёт внешнего отношения |
| [B97](../bug-fixes/issues/97-template-formula-groups.md) | 27, 29 | `template_preserves_formula_groups_above_repeating_rows`, `template_rejects_formula_in_or_below_repeating_rows` | Группа над блоком защищена и после повторного открытия. Пересечение отклоняется |
| [B98](../bug-fixes/issues/98-pivot-structural-ranges.md) | 22, 27 | `pivot_range_source_rejects_row_insertion`, `template_balanced_blocks_leave_pivot_source_in_place` | Перемещать обычный источник Pivot запрещено, при допустимом сдвиге вывода обновляются его границы |
| [B99](../bug-fixes/issues/99-table-sort-state-shift.md) | 21, 27 | `row_shift_moves_table_sort_state`, `insert_rows_moves_only_table_sort_references` | Границы сортировки и её условий сдвигаются вместе с таблицей |
| [B100](../bug-fixes/issues/100-hyperlink-relationship-target.md) | 2, 6, 18 | `open_rejects_broken_hyperlink_relationship`, `broken_hyperlink_relationship_is_checked_only_when_reading_links` | Пустая или неоднозначная связь даёт отказ, соседние адреса сохраняются. Несколько ссылок на одну запись допустимы |
| [B101](../bug-fixes/issues/101-native-memoryview-formats.md) | 15 | `write_matrix_snapshots_native_memoryview`, `write_matrix_checks_memoryview_bounds_before_numbers` | Двумерные числовые memoryview с родным порядком байтов сохраняют снимок значений |
| [B102](../bug-fixes/issues/102-python-mapping-inputs.md) | 19, 23 | `table_spec_mapping_snapshot`, `template_mapping_reads_config_sections` | Mapping принимается в TableSpec и Template.render, список пар отклоняется |
| [B103](../bug-fixes/issues/103-formula-cache-types.md) | 6 | `formula_rejects_invalid_cache_type`, `formula_cache_accepts_scalar_subclasses` | Конструктор Formula проверяет тип кеша и указывает собственное имя в ошибке |
| [B104](../bug-fixes/issues/104-external-link-encoded-target.md) | 6, 18 | `distinct_encoded_link_targets` | Уже закодированные символы внешнего адреса не кодируются повторно при сохранении |
| [B105](../bug-fixes/issues/105-table-source-xml-values.md) | 19, 20, 27 | `apply_spec_protects_xml_date`, `table_sort_rejects_xml_date`, `apply_spec_renames_table_or_header_with_existing_total`, `table_delete_clears_linked_xml_date_in_spill`, `template_rejects_marker_beside_xml_date` | Дата `t="d"` защищена от замены итогом или заголовком. Сортировка отклоняется при такой дате в теле Table, а повторение строк — при дате в строке маркера. Проверены переименование и очистка spill |

У pandas проверяется значение на входе в Ruxcel. Для `[1, None]` библиотека
pandas может сама построить `float64` с числовым NaN до вызова. В этом
случае запись отклоняется. Для пропуска подходит `pd.NA` в nullable-столбце
`Float64` или `None` в `object`. Прямой вызов `write` с `10**25` допустим,
но преобразование столбца `object` с таким числом может превысить предел
целого в Arrow. У ошибки есть контекст операции и причина переполнения.
Проверены Decimal128 и Decimal256. Для Decimal32 и Decimal64 данные,
отличные от `null`, даже число 0, дают `ValueError`. Пустой столбец
пишет заголовок, а `null` даёт пустую ячейку. См. [B69](../bug-fixes/issues/69-scalar-numeric-errors.md).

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
| 14 | Очистка листа с layout, Table и зависимым Pivot | `open_edit_clear_then_write_replaces_sheet_data_and_layout`, `clear_renamed_pivot_source_after_clearing_output`, `open_edit_clear_preserves_foreign_sheet_data` | Пройдено. Имя и сторонний sheetData остаются, источник на другом листе защищён до удаления вывода Pivot | E27, B45, B82, B87 |
| 30 | Freeze и снятие, две проекции листа, вставка строк | `worksheet_serializes_layout_and_freeze_panes`, `worksheet_removes_freeze_panes`, `freeze_panes_preserves_other_workbook_view`, `desktop_insert_rows` | Пройдено. Состояние нужной панели читается после записи. Координаты после вставки требуют сверки с Excel | E25, E34, E46, B48, B66 |
| 33 | Строковое значение и typed accessors, разреженный лист, пустая ячейка без адреса | `worksheet_writes_number`, `worksheet_writes_links_and_excel_errors`, `open_sparse_worksheet_round_trip`, `formula_groups_reject_partial_array_and_spill_changes`, `read_implicit_styled_blank` | Пройдено для значений и TypeError. Пустая C2 сохраняет Style. Момент внутренней загрузки метаданных публичная проверка не наблюдает | E15, E33, B56, B67, B88 |
| 34 | Новый файл, исходный calcPr отсутствует или отключён, edit и render | `new_workbook_requests_recalculation`, `no_op_preserves_recalculation_settings`, `value_edit_requests_recalculation`, `render_requests_recalculation` | Пройдено. При изменении запрошен пересчёт, cache сохранён. Фактический результат проверяет E46 | B77 |

## Batch, DataFrame, Arrow, buffer и streaming

[Batch](spec.md#range-и-массовая-запись) ·
[Адаптеры](spec.md#dataframe-adapters) · [Поток](spec.md#streaming-row-batches)

| № | Сценарий и fixture | Проверка | Результат и граница | Задачи |
|---|---|---|---|---|
| 15 | Изменение списка, matrix, pandas, memoryview после вызова, пересечения fill | `worksheet_batch_writes_snapshot_values`, `matrix_and_dataframe_snapshot_before_read_or_commit`, `worksheet_writes_two_dimensional_memoryview`, `overlapping_fills_preserve_last_write_and_style`, `fill_preserves_formula_cache`, `batch_dates_respect_style_order` | Пройдено. Остаются исходные данные, последняя запись и относящийся к ней cache. Проверен порядок изменения стиля и записи дат | E28–30, B28, B75, B86 |
| 16 | pandas, Polars, Arrow Table и RecordBatch, словарь, Decimal, null, пустые колонки | `worksheet_writes_arrow_pandas_and_polars_dataframes`, `arrow_record_batch_maps_dictionary_decimal_and_missing_values`, `empty_dataframe_writes_only_headers_and_requires_columns`, `worksheet_reports_missing_dataframe_extra` | Пройдено. Чай, 42.5, False, blank и headers сохранены. Отсутствие pyarrow моделируется. Даты и время см. в строках 8–9 | E31, B53, B84, B86 |
| 17 | Matrix и DataFrame с парами Ada/2, Lin/1, `sort_by` по имени rank и индексу 2 | `table_sort_key_selects_rank`, `desktop_sales_report` | Пройдено. Во всех четырёх случаях в книге и после открытия получены Lin/1, Ada/2 с заголовками name, rank. В отчёте сортировка Amount по убыванию даёт 20, 10 | E31, E47 |
| 18 | Path и bytes, пропуски, ограничение колонок, Link, поздняя ошибка, close | `scan_batches_preserves_gaps_and_link_metadata`, `scan_batches_closed_iterator`, `scan_batches_open_iterator_reports_late_error` | Пройдено для текущего API. Ошибка в A2 приходит на второй итерации. Закрытый поток не выдаёт новые строки, прежние доступны. Границы LoadLimits и преждевременный выход проверены отдельно ниже | E32, E48–49, B74 |

## Table, Pivot и sortState

[Excel Table](spec.md#excel-table) · [Pivot](../../adr/0003-pivot-dependency-rules.md)

| № | Сценарий и fixture | Проверка | Результат и граница | Задачи |
|---|---|---|---|---|
| 19 | Sales, явные headers и header_first_row, apply_spec, totals, удаление | `excel_table_round_trip`, `excel_table_writes_all_totals_functions`, `table_column_format_is_independent_of_direct_style`, `excel_table_name_reuse_keeps_old_handles_invalid`, `excel_acceptance_totals` | Пройдено при наличии body. Проверены стиль, формат колонок, пять функций итогов и недействительные старые ссылки. Итоги входят в dimension. Границы пустого body проверены ниже | E35–36, E46, B27, B39, B47, B53, B64, B87 |
| 20 | Два равных ключа, Formula, Style и Link в строках, blank в конце | `excel_table_apply_spec_sorts_body_atomically`, `opened_table_sort_moves_direct_styles_with_formula_and_link`, domain `keeps_blanks_last_with_descending_keys` | Пройдено. Порядок равных ключей сохранён, вместе со строкой переезжают ссылка и формула | E36, B35, B52 |
| 21 | Прочитанный sortState у Sales и при редактировании totals | `desktop_sales_report`, `table_totals_patch_prefixed_xml_preserves_sort_state` | Пройдено. В XML сохранены диапазон и направление. Применение фильтров вне v1 | E37, B47 |
| 22 | Sales → Summary, переименование, удаление вывода и общий cache | `desktop_sales_report`, `open_edit_marks_pivot_cache_for_refresh`, `clear_pivot_keeps_shared_cache_until_last_output` | Пройдено. Проверены связи, источник, записи и refreshOnLoad. Обновление в Excel ожидает E46 | E37, B45, B82–83 |

## Template, conditional formatting и неподдерживаемые объекты

[Template](spec.md#template) · [Правила сохранения](spec.md#implementation-decisions)

| № | Сценарий и fixture | Проверка | Результат и граница | Задачи |
|---|---|---|---|---|
| 23 | `root.customer.name`, независимые результаты render и snapshot входной книги | `template_renders_scalar_placeholders`, `template_snapshots_batch_writes_and_styles` | Пройдено. Подставлено Ada, исходный шаблон не изменён | E38, B29 |
| 24 | Одиночный placeholder с числом, датой и временем в root и item | `desktop_sales_report`, `template_missing_scalar_preserves_blank_and_formula_style`, `template_dates_keep_formats_in_repeated_rows`, `template_scalar_errors_name_source` | Пройдено. A2 = 50 типа NUMBER. С форматами книги дата и полночь сохраняют DATE и DATETIME. При отказе указана исходная ячейка. Приоритет явных форматов разобран ниже | E38, B64, B68, B86 |
| 25 | Текст с двумя значениями, дата, bool и None | `template_interpolates_multiple_scalars`, `template_distinguishes_escaped_braces_from_text` | Пройдено. В тексте получены `2024-01-02 and TRUE`, пустая подстановка и буквальные скобки | E38, B68 |
| 26 | Пропущенный ключ, лишний ключ, явный None, недопустимый блок | `template_renders_scalar_placeholders`, `template_missing_scalar_in_repeating_rows`, `template_repeats_rows`, `template_rejects_bad_markers` | Пройдено. Отсутствующий путь и пересечение merge отклонены, лишний ключ проигнорирован. Непарные, разноимённые, вложенные и пересекающиеся маркеры дают ValueError в обоих видах шаблона | E38–39 |
| 27 | От 0 до 4 элементов, группы строк со стилями и высотой | `template_repeats_rows`, `opened_template_repeats_rows_in_package`, `template_moves_row_heights`, `template_repeats_patched_styles_without_inheriting_markers`, `template_repeating_rows_update_sheet_dimension`, `template_repeats_implicit_styled_blank` | Пройдено. Маркеры исчезают, значения, ссылки и оформление повторяются. Границы листа учитывают и пустые оформленные ячейки | E39, B50, B58, B87–88 |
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

Сценарии на рабочей сборке `4f8a69497911` от 2026-12-18. Исходные
воспроизведения до исправлений сохранены в Answer задач. Не проверены
реакция desktop Excel на изменения и ZIP64 и фактические большие объёмы.
Результаты этой таблицы относятся к проверкам через API и независимый XML.

| Сценарий | Вход и проверка | Результат |
|---|---|---|
| 4, 18 · [L1 и L5](issues/49-enforce-streaming-limits.md#answer) | [stream_limits.py](../../../tests/e2e/installed/stream_limits.py), `limits_signature`, `scan_inclusive_limits`, `trusted_source_ratio`, [typing](../../../tests/e2e/test_installed_typing.py) | Пройдено. Позиционный и именованный source, старый вызов, None и LoadLimits() дают одинаковые пределы. 32 767 букв отклонены при 100 и прочитаны с доверенным ratio. Конструктор принимает позиционные и смешанные вызовы. Дублированный параметр отвергается |
| 18 · [L2](spec.md#проверка-лимитов-потока) | Два листа, обе metadata, path и bytes. `scan_depth_failure_keeps_complete_batches`, `scan_checks_metadata_xml_depth`, `hyperlink_relationship_depth_requires_metadata`, `unread_sheet_declared_limits`, `scan_counts_inflated_bytes`, `actual_ratio_failure_preserves_previous_batch` | Пройдено. Равенство допустимо, повторный проход не удваивает сумму. Проверены занижение распакованного размера и завышение сжатого, пропуск XML, глубина за end_column. Поздний OSError сохраняет готовую порцию, при предварительном поиске ссылок отказ наступает сразу. XML непрочитанного листа не проверяется |
| 16, 19–22 · [L3 и L3.1](../bug-fixes/issues/53-table-without-body.md#answer) | [table_body.py](../../../tests/e2e/installed/table_body.py), `table_creation_requires_data_row`, `empty_frame_needs_data_only_for_table`, `table_cannot_shrink_to_zero_data_rows`, `empty_source_table_preserves_totals`, `empty_pivot_source_rename_updates_both_caches`, B93 | Пройдено. Атомарный ValueError для нуля строк в обеих ветвях, сохранность очереди, заголовков, соседей и групповой ссылки. Строка Blank допустима. Проверены headerRowCount=0, удаление, расширение и разрешённые правки пустой таблицы с сохранением формул и их отсутствия |
| 3, 5, 23 · [L4](issues/52-zip64-compatibility.md#answer) | [zip_limits.py](../../../tests/e2e/installed/zip_limits.py), `small_workbooks_use_classic_zip`, `zip_directory_overflow_preserves_workbook_and_target`, [границы полей ZIP](../../../src/adapters/classic_zip.rs) | Пройдено. Writer, patcher и render сохраняют классический ZIP. При 65 536 записях отказ без частичных bytes и изменения прежнего файла. После удаления лишней связи 65 535 записей сохраняются. [Шесть образцов](issues/52-zip64-compatibility.md#образцы-для-e46) ожидают Excel |
| 6, 18, 23 · [L6.1–L6.2](../bug-fixes/issues/106-source-str-without-formula.md#answer) | [source_values.py](../../../tests/e2e/installed/source_values.py), `source_text_round_trip`, `source_last_row`, `source_style_patch_preserves_empty_text_blanks_and_caches` | Пройдено. TEXT 0012, пробелы, начальный знак равенства и стиль даты сохранены. Пустое v даёт TEXT и продлевает выдачу, отсутствие v даёт EMPTY в обеих формах XML |
| 6, 18, 23 · [L6.3–L6.8](../bug-fixes/issues/107-source-boolean-values.md#answer) | `source_boolean_round_trip`, `invalid_boolean_rejects_open_and_selected_batch`, `skipped_boolean_still_checks_xml_depth`, [пропуск индексов](../bug-fixes/issues/109-scan-values-before-start-row.md#answer) | Пройдено. 0 и false, 1 и true совпадают, включая XML-пробелы, регистр, CDATA и cache. Проверены Blank, явный пустой и отсутствующий кеши, повторная запись 0/1. Для 2, yes, 00 и внутреннего пробела проверены адресный OSError при открытии и ValueError в выбранной порции. Пропущенные значения не мешают shared formulas |

### Повторная проверка B84–B86

На `15f43f1` вне первого прогона из 1 998 тестов обнаружены три
расхождения. На `cc07fcd` их исходные примеры и замечания ревью B86
прошли повторную проверку.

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
  В обоих вариантах шаблона бесконечность и потеря точности дают
  ValueError, неверный тип — TypeError. Диагностика содержит
  `Template.render` и исходный адрес Report!A2 для root или Report!B4
  для item. Повторный render с корректными числами проходит.

#### Явные форматы в шаблонах

| Сценарий | Проверка | Результат |
|---|---|---|
| Явный General, сброс, именованный стиль и прямой формат в теле Table | `compiled_template_keeps_explicit_general`, `template_respects_general_table_column_without_restoring_overrides` | При компиляции явный General и сброс сохранены. В обоих видах шаблона General столбца даёт NUMBER после открытия, отличный прямой формат сохраняет приоритет |
| Исходные numFmtId 11, 20, 37, 46, 49 и 164 с кодом General у 164 | `template_preserves_source_number_format_id`, `template_preserves_source_xf_after_removing_table_format` | В XML сохранены ID, флаги XF и правка шрифта, в том числе после снятия формата Table. Для указанных кодов после открытия получен NUMBER 46023.5 |
| Очистка, повторная запись и жирный шрифт в столбце General | `template_date_after_clearing_table_format_and_patching_font` | При компиляции очищенная A2 получает DATE и жирный шрифт, соседняя A3 сохраняет General. Если сначала сохранить шаблон, у обеих ячеек numFmtId=0 и после подстановки действует General столбца |
| Снятие унаследованных General и 0.000 через apply_spec | `template_dates_after_removing_table_column_formats` | При отсутствии прямого кода дата получает формат книги. Прямой patch, включая совпадающий код, сохраняется при снятии в текущей книге |

Граница восстановления из XLSX подтверждена отдельно в
[B86](../bug-fixes/issues/86-batch-date-formats.md#answer).
По исходному XF с `numFmtId=0` без других признаков нельзя отличить
явный General от отсутствия формата. Без формата столбца Table в таком
случае применяется формат даты Workbook.

По [B64](../bug-fixes/issues/64-preserve-table-column-formats.md) формат
столбца хранится отдельно от прямого Style. Если до снятия сохранить
и снова открыть книгу, совпадающие коды ячейки и столбца `0.000`
неразличимы и снимаются вместе. Отличающийся `0.0000%` сохраняется.
Проверен и переход с `0.000` на General с последующим снятием. В открытой
книге восстанавливается исходный `0.000`, отличный от последнего кода
столбца. В новой книге исходного XF нет и применяется формат даты Workbook.

### Границы листа и пустые ячейки

| Сценарий | Проверка | Результат |
|---|---|---|
| Запись относительно B2 во всех направлениях, очистка и прямой Style | `open_edit_expands_sheet_dimension`, `open_edit_sheet_dimension_after_clear_or_style`, `open_edit_keeps_untouched_sheet_dimension` | После записи E8 границы B2:E8, со стилем в F9 — B2:F9. После очистки E8 остаётся B2, после очистки листа — A1. На нетронутом листе исходный dimension сохранён |
| Отсутствующий dimension, чужие элементы с тем же именем и array Formula | `open_edit_sheet_dimension_preserves_extensions`, `open_edit_sheet_dimension_ignores_foreign_rows_and_cells`, `open_edit_write_ignores_foreign_array_formula` | Отсутствующий элемент не создаётся. При расчёте границ учтены ячейки в пространстве имён листа. Чужая Formula не мешает записи в G8 |
| Пустая C2 с кодом 0.00 без атрибута r после B2 | `read_implicit_styled_blank`, `edit_implicit_styled_blank`, `open_edit_sheet_dimension_includes_implicit_styled_blank` | В read и edit прочитан формат 0.00. После очистки B2 сохранилась C2, после очистки C2 осталась B2. Запись числа и смена Style не дублируют C2. У неизменённого листа сохранён исходный XML |
| Начало строки, соседние пустые ячейки, граница XFD1048576 | `insert_rows_then_edit_implicit_styled_blanks`, `implicit_styled_blank_at_worksheet_limit`, `reject_cell_content_without_address` | После вставки и правок позиции A3, C3, D3, E3 и F3 сохранены. Вставка за пределы листа отклонена без потери стиля, после очистки крайней ячейки проходит. Значение и Formula без r по-прежнему дают OSError при открытии |

[B87](../bug-fixes/issues/87-edited-sheet-dimension.md) проверяет
`dimension` по конечным ячейкам изменённого листа, включая пустые со стилем.
[B88](../bug-fixes/issues/88-implicit-blank-style.md) проверяет их позиции.
В начале строки пустая ячейка без адреса занимает A, далее — следующую
колонку после предыдущей ячейки. В обоих вариантах шаблона при 0, 1 и 3
повторах проверены также координаты, оформление и сторонний атрибут.

### Контрольные наблюдения

- B56, B65, B71. В `scan_batches_ignores_extension_text_in_shared_formula_and_number`
  посторонний текст XML больше не мешает чтению. До и после правки C1
  сохраняются `=LOG10(C1)`, cache 0, число 7 и `=LOG10(C2)`. Проверены
  read, edit, повторное открытие и исходный поток.
- В строке с `t="s"` для `0012`, `t="b"` для 0 и 1, `t="str"` с `f`
  для строкового cache `0012` результаты read, edit, render и scan совпали.
  До B106 и B107 после замены XML на `t="str"` с `v=0012` без `f` первые три пути дают
  NUMBER 12, поток — TEXT `0012`. При `t="b"` с буквальным `v=false`
  все четыре дали True. После этого наблюдения в [Q6](issues/50-code-acceptance.md#q6-неоднозначные-значения-исходных-ячеек)
  согласованы TEXT `0012` и BOOLEAN False. Оба результата подтверждены на новой сборке.
- При согласованной замене имени ZIP, Target и Override на `sharedStrings.XML`
  прочитано `0012`. При `sharedStrings.dat` получен отказ для Report!A1
  с `shared string index out of range`, OSError при открытии и ValueError
  на итерации. Произвольный путь SST не обещан. В B82 смешанный регистр
  файлов .rels проверен для Worksheet, Pivot и caches. Для
  `xl/_rels/workbook.xml.rels` нужен исходный регистр.
- B47, B87. При добавлении `sum` к Sales A1:A2 оба сохранения дают
  Table A1:A3 и `=SUBTOTAL(109,[Amount])` в A3. У writer, patcher
  и результата открытого Template `dimension` теперь равен A1:A3.
  Независимый reader видит итоги. Проверка в Excel остаётся в E46.
- B72, B82, B83. `relationship_namespace_preserves_link_and_table`
  проверяет буквальные и числовые ссылки XML в URI. По контролю координатора
  `ExcelTable.delete` удаляет внутренние связи этого листа на ту же часть
  Table, включая `urn:vendor/table`, сохраняя внешние и другие цели.
  После `Worksheet.clear` со сторонней связью на удалённую часть Table
  или Pivot сериализация отклоняется. Это граница best-effort для чужих
  объектов.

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

История до повторной приёмки. По [команде подготовки комплекта](desktop-excel-checklist.md#подготовка-комплекта)
на `cc07fcd` прошли 10 тестов и получены 13 XLSX в
`target/desktop-excel-CS2NK7nq/` вместе с чек-листом и `SHA256SUMS`.
Это локальный каталог вне Git. При повторном запуске
[генераторов](../../../tests/e2e/installed/workbook.py) создаётся новый.
Для всех файлов проверены SHA-256, CRC, отсутствие дублей частей и
синтаксис XML. При обходе `worksheet.values` в отдельной среде
`target/ruxcel-ooxml-check` с openpyxl 3.1.5 в обычном режиме и при
`read_only=True` подтверждены строки отчётов, формулы итогов и End.

Книги с Pivot собраны из синтетического OOXML. Для проверки с
[исходной сводной таблицей Excel](desktop-excel-checklist.md#контроль-с-исходной-сводной-таблицей-excel)
нужен файл из Excel. Открытие без восстановления, пересчёт, refresh
и эталоны вставки на Windows 11 остаются в
[E46](issues/46-desktop-excel-acceptance.md).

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

В [отчётах](desktop-excel-checklist.md#отчёты-и-pivot) сверить в Excel
Table Sales A1:A3, формат `0.00`, заголовок C1:D1, высоту 24 и закрепление
первой строки. В трёх книгах с Pivot проверить источник Sales и шкалу
от красного (10) до зелёного (40).

`excel_acceptance_totals` создаёт `totals-created.xlsx`,
`totals-edited.xlsx` и `totals-rendered.xlsx`. Для Report и Fields
после сохранения в файл и в bytes совпали диапазоны Table и `dimension`
(A1:A3 и A1:I4 соответственно). В каждом файле проверены десять формул
SUBTOTAL для пяти функций. Проверены заголовки с `@`, `FILTER(X)`,
возвратом каретки и буквальным `_x000D_`. После пересчёта ожидаются 5
в Report!A3 и 30, 400, 5, 2, 3, 12, 13, 17, 19 в Fields!A4:I4.
[Чек-лист итогов](desktop-excel-checklist.md#итоги-table) задаёт также
контрольную замену значения и фильтрацию.

`desktop_insert_rows` сохраняет пары `before-insert-N.xlsx` и
`after-insert-N.xlsx`. При сохранении в файл и повторно в bytes тест
проверяет неизменность значений 10, 20, 30 в столбце B, пустую вставленную
ячейку, merge, адрес и цель ссылки, `topLeftCell` и две межлистовые формулы.
End перемещается из B7 в B8 и входит в `dimension`. В Summary!A1
используется SUM по абсолютному диапазону на Sales Data, в A2 — сумма
трёх ячеек с разными видами ссылок. После пересчёта ожидается 60 в обеих.
Координаты ниже получены в Ruxcel до [сверки с Excel](desktop-excel-checklist.md#вставка-целой-строки).

| Перед N | Dimension после | Merge после | Hyperlink после | topLeftCell | SUM в A1 | Ссылки в A2 |
|---|---|---|---|---|---|---|
| 1 | B2:D8 | C4:C6 | D4:D6 | B7 | `$B$4:$B$6` | `B4, $B5, B$6` |
| 4 | B1:D8 | нет | D3:D6 | B7 | `$B$3:$B$6` | `B3, $B5, B$6` |
| 7 | B1:D8 | C3:C5 | D3:D5 | B6 | `$B$3:$B$5` | `B3, $B4, B$5` |

В `after-insert-4.xlsx` у D4 есть стиль без значения, гиперссылка
охватывает D3:D6. Обычное чтение openpyxl возвращает URL, потоковое —
`None`. Отображение D4 в Excel ещё не проверено.

Для вставки **внутри merge** отдельно взять `before-insert-1.xlsx` и
вставить перед строкой 4. На этой сборке `insert_rows(4)` возвращает
ValueError о пересечении merge. Парная книга для N=4 намеренно не содержит
merge и позволяет проверить hyperlink и freeze panes независимо. Источник
нормативного поведения здесь — desktop Excel, итог фиксирует [E46](issues/46-desktop-excel-acceptance.md).
