# 51. Проверять уникальность заголовков Excel Table до записи

Type: task
Status: claimed
Blocked by: 35

## What to build

Отклонять дубликаты с `ValueError` при валидации Table, включая имена, отличающиеся регистром.

## Проблема и воспроизведение

На `7ebc597` через установленный Python API. `write_matrix('A1', [[1, 2]], table=TableSpec(headers=['Name', 'name']))` заменяет содержимое и создаёт Table. Новый writer падает на `to_bytes()` с `Column name 'name' already exists`, при редактировании XML может содержать оба имени. Похожий случай есть у Arrow.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить создание через матрицу, DataFrame, существующий диапазон и изменение через `apply_spec`. Проверить неизменность содержимого, формул и Tables после отказа в новой и открытой Workbook.
- [x] Разные имена по-прежнему допустимы, вне Table дубликаты headers разрешены. Закрепить положительный и отрицательный контроль с сохранением.
- [x] Проверять явные заголовки при создании и изменении по тому же правилу непустого текста, что и `header_first_row=True`. Для пустого имени исключить противоречие между заголовком листа, функцией итогов и `tableColumn`.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

Диагностика на `8874e83` подтвердила также точные дубликаты при
`apply_spec` и пары `Имя`/`имя` на всех четырёх путях. Для pandas
с одинаковыми именами колонок преобразование в Arrow падает даже вне
Table. Проверить и случай явной замены исходных имён на разные headers.
Ошибки реального публичного вызова должны указывать метод, лист и адрес.

Ревью [39](39-table-spec-serialization.md) на `efc87d8` обнаружило ещё
один обход проверки заголовков. После `write_matrix("A1", [[42]],
table=TableSpec(headers=[""], name="Sales", totals={"": "sum"}))`
в листе и SUBTOTAL оказывается Column1, в Table XML записан пустой заголовок.
Это непустая таблица с некорректным именем, отдельно от вопроса Q3.

При `spec.headers = None` и смене `spec.range` с `A1:A2` на `A1:B2`
проверка ширины пропускается. В XLSX появляется Column2, хотя
`tableColumns count="1"`. Проверять итоговую ширину существующих или
явно заданных headers до применения как для расширения, так и для сужения.

## Answer

При создании Table сравнивались исходные строки с учётом регистра.
`apply_spec` проверял только длину явно заданного списка. Теперь
`TableData::validate_headers` проверяет итоговую ширину, непустые имена
и их уникальность по Unicode `to_lowercase()` до записи. Исходный регистр
сохраняется. В `ValueError` указаны метод, лист и адрес или диапазон.

Для pandas с повторяющимися метками столбцов `write_dataframe` передаёт
в Arrow упорядоченные Series через `Table.from_arrays`. Сохраняются оба
столбца без Table и при замене заголовков на разные имена. MultiIndex
в строках или колонках отклоняется до преобразования.

Проверки выполнены через установленный пакет на CPython 3.14 после
`bash target/ruxcel-rebuild.sh`.

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'rejects_invalid_headers or duplicate_dataframe or pandas_multiindex'` — 39 passed.
- Тот же запуск с `-k 'table or dataframe or arrow or pandas or matrix or pivot'` — 118 passed, включая целевые. Для новой и открытой Workbook сверены ячейки, Formula и cache, Tables, ZIP/XML до и после отказа, commit и повторного открытия.
- `cargo test --offline --locked --manifest-path src/domain/Cargo.toml table_sort` — 4 passed. Прошли `cargo fmt -- --check`, `cargo check --offline --locked --lib`, `cargo clippy --offline --locked --all-targets -- -D warnings` и `uv run mypy scripts/*.py` (2 файла).
