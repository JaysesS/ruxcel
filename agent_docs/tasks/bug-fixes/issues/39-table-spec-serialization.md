# 39. Сохранить Style и totals Excel Table в новом XLSX

Type: task
Status: claimed
Blocked by: none

## What to build

Передавать в XLSX выбранный стиль, диапазон и все пять функций итогов. Изменения через `apply_spec` должны переживать сохранение.

## Проблема и воспроизведение

На `9195508` через установленный Python API. Вызвать `write_matrix` с `TableStyleMedium4` и `totals` или добавить итоги через `apply_spec`. В XML оказывается `TableStyleMedium9`, при открытии пропадают функции итогов.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить `test_excel_table_round_trip`, `test_excel_table_apply_spec_sorts_body_atomically`, `test_excel_table_writes_all_totals_functions` без ослабления проверок.
- [x] Проверить XML, повторное открытие и контроль без итогов, сохранность данных и заголовков.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `9195508` упали все три обязательных теста. Writer оставлял
`TableStyleMedium9` из rust_xlsxwriter. Диапазон, `totalsRowCount="1"`,
функции столбцов и формулы `SUBTOTAL` уже были в XLSX, но reader искал
только `totalsRowShown`.

В существующем проходе по ZIP новой Workbook адаптер сопоставляет Table
по имени, применяет выбранный стиль или снимает его при `None` и добавляет
`totalsRowShown="1"` для итогов. Reader учитывает `totalsRowCount` при
отсутствии `totalsRowShown`. Изменения через `apply_spec` проверены при
добавлении и снятии итогов и стиля. Проверки включают все пять функций,
формулы, диапазоны Table и autoFilter, заголовки, данные, связи частей XLSX
и стиль соседней Table после удаления, commit и повторного открытия.
Запись формул итогов при редактировании исходного XLSX относится к B47.

Проверки на пересобранном через `bash target/ruxcel-rebuild.sh` wheel
для CPython 3.14 прошли.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'excel_table or add_table or opened_table' --tb=short` — 58 passed.
- `cargo test --manifest-path src/adapters/Cargo.toml --offline --locked --lib writes_` — 4 passed.
- `cargo fmt -- --check` и `cargo fmt --manifest-path src/adapters/Cargo.toml -- --check` прошли.
- `UV_CACHE_DIR=target/check-cache UV_PROJECT_ENVIRONMENT=target/ruxcel-check UV_NO_SYNC=1 uv run mypy scripts/*.py` — 2 файла без ошибок.
- Дополнительно через установленный API проверены 60 встроенных стилей
  на двух листах с чередующимся созданием Table. После двух сохранений
  стиль и диапазон сверены с XML, итоги со входными данными.
