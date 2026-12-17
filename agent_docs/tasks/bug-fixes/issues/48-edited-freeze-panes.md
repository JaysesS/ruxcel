# 48. Записывать freeze panes внутри sheetView и сохранять исходную панель

Type: task
Status: claimed
Blocked by: none

## What to build

Панель относится к нужному `sheetView`. Сохранение без правок не меняет параметры существующей панели.

## Проблема и воспроизведение

На `500ba41` через установленный Python API. Открыть для редактирования лист без закрепления, вызвать `freeze_panes(1, 1)`, сохранить. Элемент `pane` оказывается рядом с `sheetView`. При сохранении без правок ранее закреплённой книги теряются `topLeftCell="B2"` и `activePane="bottomRight"`.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить структуру XML вновь закреплённого и изменённого Worksheet для разделения строк, колонок и обоих направлений.
- [x] Проверить два сохранения, неизменённые параметры и корректную очистку, повторное открытие и контроль на другом листе. Эталон поведения при insert_rows остаётся в ручной приёмке.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Из ревью [44](44-self-closing-sheet-data.md) на `4843fbe`. При `<pane xSplit="1" ySplit="1" state="split"/>` явный `freeze_panes(1,1)` оставляет `split`. Сохранение неизменённой панели по числу строк и колонок нужно отличать от явной замены. Проверить обе операции с одинаковыми координатами, разными состояниями и двумя сохранениями. На обычной frozen-панели B44 уже сохраняет исходные атрибуты при no-op.

## Answer

На `abaeb97` поиск по префиксу `<sheetView` попадал в `sheetViews`, а сравнение
только координат сохраняло `split` при явном закреплении. Чтение требовало
`ySplit` и теряло закрепление одних колонок. Теперь reader и patcher работают
с основным окном `workbookViewId="0"` независимо от порядка представлений и
префиксов XML. При необходимости создаются `sheetViews` и `sheetView`. Новая
панель предшествует `selection`, задаёт `topLeftCell`, `activePane` и разделение
по нужным осям. Сохранение без правок оставляет исходные параметры, в том числе
у `split`, который не считается закреплением. При замене или очистке удаляются
ссылки `selection` на прежние панели.

`freeze_panes(0, 0)` снимает закрепление и сразу даёт `None` при чтении, как после
переоткрытия новой книги. Ранее закрепление 1 048 576 строк или 16 384 колонок
приводило к позднему `RuntimeError` в writer. Теперь вызов отклоняется до изменений
с `ValueError`, поскольку для прокрутки нужна хотя бы одна ячейка. Проверены
сохранность предыдущего состояния и последняя допустимая `XFD1048576`. Чтение
исходных файлов этой валидацией не ограничено.

После пересборки установленного wheel проверены ZIP/XML, оба режима Workbook,
два сохранения, повторное открытие, соседний лист и другое окно. В выборке
37 passed, из них 27 новых случаев. Для Rust прошёл 1 тест.

```sh
bash target/ruxcel-rebuild.sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=short -k 'freeze_panes or freezes_split or out_of_bounds_panes or clear_then_write_replaces_sheet_data_and_layout or writes_first_cell_in_empty_sheet or preserves_empty_sheet_layout_attributes or cell_and_worksheet_clear_remove_content_and_layout'
cargo test --manifest-path src/adapters/Cargo.toml --locked --offline parses_layout_without_python
```

`cargo check --locked --offline --lib`, `cargo fmt -- --check` для корня и
adapters и `mypy ruxcel.pyi` прошли. При отдельном запуске mypy на исключённом
из обычной проверки файле E2E те же 10 ошибок, что и на `abaeb97` (сверено
через `--shadow-file`). Ручная приёмка `insert_rows` в desktop Excel остаётся
отдельной.
