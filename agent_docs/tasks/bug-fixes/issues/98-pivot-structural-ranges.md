# 98. Сохранить границы источника и вывода Pivot при сдвиге строк

Type: task
Status: claimed
Blocked by: 45, 82, 91

## What to build

Запрещать структурное изменение обычного диапазона источника Pivot, включая сдвиг. При допустимой вставке выше вывода учитывать новую позицию в модели и XML. Учитывать перестройку строк Template. Сохранить неизменные диапазоны и прежние правила для источника Table.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. В `_with_pivot_package` задать `sheet="Data" ref="A5:A6"`, вывести Pivot на втором листе. Вставить строку перед 1 или 5, либо повторить блок A1:A3 с одним элементом. Значения источника смещаются, но в XML остаётся A5:A6. При вставке над выводом A4:B7 область `location` и проверка следующей вставки также остаются на старых координатах.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить отказ до изменения для источника, вставки до, на первой строке и внутри диапазона. Не изменять поведение правки значений и вставки ниже. Проверить явную вставку и вставку через add_table.
- [x] Проверить выходную область, защиту после сдвига, повторные действия, несколько листов, нулевое и ненулевое изменение числа строк при подстановке. Сопоставить диапазоны, связанные части, значения и refresh в XML и после повторного открытия.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

До исправления оба пути вставки пропускали сдвиг обычного источника перед
первой строкой и на ней (4 упавшие проверки). После вставки двух строк выше
`A4:B7` повторная вставка на строке 6 ошибочно считалась пересечением вывода.
Template менял положение данных без учёта границ Pivot.

`insert_rows` и `add_table` теперь отклоняют сдвиг обычного источника до
изменения книги. При допустимой вставке вывод перемещается вместе с ячейками.
Template проверяет пересечения и итоговое смещение по всем блокам каждого
листа, включая взаимно компенсирующие сдвиги. При отказе сообщает лист и
диапазон Pivot. Для вывода учтена нижняя граница листа даже при пустой
последней строке. Патчер обновляет `location/@ref` только у перемещённого
вывода. Проверены повторное открытие, значения, ссылки на части, refresh,
два вывода с общим cache и защита источника Table.

Проверки на установленном пакете CPython 3.14 после `bash target/ruxcel-rebuild.sh`

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pivot or template_moves_table or template_preserves_formula_groups_above_repeating_rows or template_rejects_empty_formula_group_member_at_marker or template_rejects_table_inside_repeating_rows or template_styles_follow_repeated_and_inserted_rows or insert_rows and (table or bounds)'` — 191 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline pivot` — 1 passed.
- `cargo fmt -- --check` для корня, adapters и application, `ruff-check` и `mypy` для `tests/e2e/installed/workbook.py` прошли.
