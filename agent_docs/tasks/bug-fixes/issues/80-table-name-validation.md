# 80. Проверять имена новых таблиц и переименования до изменения Workbook

Type: task
Status: resolved
Blocked by: 27, 30, 35

## What to build

По требованию [E50](../../excel-engine/issues/50-code-acceptance.md) проверять новые имена Table до записи. Для новых имён и переименования проверить границу 255 символов и совпадение с адресом A1 внутри листа. Не менять согласованную грамматику имён, используемую ранее в B30 для структурированных ссылок, и не переименовывать исходные таблицы.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. `write_matrix('A1', [[10]], table=TableSpec(name='A1',headers=['Value']))` допускает совпадение имени с адресом ячейки. `name='Name'*64` сохраняет 256 символов. Повторное открытие возвращает оба значения. Создать без имени Table1 в A1:A2 и Table2 в C1:C2, выполнить commit и удалить Table1. Следующий вызов `write_matrix` в E1 без имени падает с `add_table: invalid or duplicate table name` при свободном диапазоне.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить обе стороны границ, смешанный регистр, коллизию с именем на другом листе, автоматический выбор имени в занятой последовательности, `A1048577` вне границ. Сохранить разбор существующих `RC`, `R2C`, `R2C1` в [B30](30-insert-row-reference-tokens.md). Если какой-то вариант меняет согласованный контракт, зафиксировать неоднозначность и не менять такой вариант без решения.
- [x] Проверить создание через матрицу, DataFrame, `add_table` и `apply_spec` в новой и открытой книге. При отказе сохранить значения, таблицы и ссылки на них. Проверить XML, повторное открытие, диагностический контекст и документацию.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `172e6a5` воспроизведены пропуск адресов A1 и
отсутствие листа и диапазона в ошибке `apply_spec` при дубликате. В отдельных
циклах TDD воспроизведены приём 256 символов и коллизия после удаления Table1.

Вместо двух проверок в bindings создание и переименование вызывают
`TableData::prepare_name` до изменения книги. Сохранилась грамматика ASCII,
поэтому 255 символов соответствуют 255 байтам. Для проверки A1 имя приводится
к верхнему регистру и передаётся в `cell_position`. Так `aB001` и `xFd1048576`
отклоняются, а `A0`, `A1048577`, `xFe1`, `RC`, `R2C` и `R2C1` допустимы.
Неизменённое исходное имя при правке стиля сохраняется. Для автоимени выбран
прежний начальный номер `tables.len() + 1` с поиском первого свободного номера
вверх без учёта регистра по всей книге. Номер для свободного диапазона после
удаления Table1 при занятой Table2 теперь равен 3.

В новой и открытой книге проверены четыре операции, диагностика, сохранение
значений, ссылок на объекты и структурированных ссылок в Formula при отказе,
повторное открытие и ZIP/XML. Описание `TableSpec` совпадает в runtime и stub.

- После `bash target/ruxcel-rebuild.sh` на CPython 3.14
  `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'table_name or insert_rows_shifts_only_a1_references or table_creation_reports_operation or insert_rows_preserves_whole_table_reference_outside_a1_grid or excel_table_delete_preserves_neighbor or pivot_rename or renamed_pivot_source or apply_spec or add_table_requires_commit'` — 223 passed.
- `cargo test --locked --offline --manifest-path src/domain/Cargo.toml limits::tests` — 2 passed.
- Для корня и domain прошли `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings`. Прошли Ruff для тестов и stub, `mypy scripts/*.py` и `scripts/check_api_docstrings.py`.
