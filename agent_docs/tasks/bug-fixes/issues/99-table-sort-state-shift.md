# 99. Переносить диапазоны исходного sortState при сдвиге Table

Type: task
Status: claimed
Blocked by: 47, 91

## What to build

При переносе Table сохранять смысл прочитанного sortState. Учитывать применимые адреса и не менять остальные метаданные сортировки.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. Открыть Table A3:B5 с `sortState ref="A4:B5"` и `sortCondition ref="B4:B5"` как у самой Table, так и внутри autoFilter. После `insert_rows(1,count=5)` таблица и фильтр в A8:B10. Оба диапазона сортировки остаются на прежних строках.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить оба расположения sortState, несколько условий, вставку строк и сдвиг при подстановке. Убедиться в правильном направлении и отсутствии повторного сдвига.
- [x] Проверить XML, связанные части, повторное сохранение и чтение, отсутствие изменений в соседней таблице. Новый публичный API сортировки не нужен.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `17937b5` после вставки пяти строк Table и autoFilter сместились с
`A6:B8` в `A11:B13`, но sortState сохранил `A7:B8`. При сокращении и
расширении повторяемого блока остались те же исходные адреса.
`TableXml::parse` пропускал sortState у Table и внутри autoFilter.

Теперь `patch` и `patch_range` переносят ссылки sortState и его прямых
sortCondition из исходного диапазона Table в итоговые строки. Повторное
сохранение не складывает сдвиги. В исходном примере обе сортировки получили
`A9:B10`, условия — `B9:B10`. Проверены несколько условий, сокращение и
расширение блока, компенсация сдвига вставкой, одиночный адрес и `$D2:D$2`,
атрибуты и содержимое расширений, соседняя Table, связи ZIP и повторное открытие.

После пересборки через `bash target/ruxcel-rebuild.sh` на CPython 3.14
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'sort_state or table_sort_references or template_moves_table or table_totals_patch or add_table_with_headers_shifts_existing_table or table_column_format_resize'`
прошли 37 тестов, включая 5 новых. Прошли `cargo fmt -- --check`,
`cargo check --offline --locked --lib`, `cargo clippy --locked --offline --lib -- -D warnings`,
`ruff-check` и `mypy --strict` на выделенных новых тестах с их используемыми функциями.
