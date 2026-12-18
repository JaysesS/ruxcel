# 85. Предупреждать при открытии книги с внешними подключениями

Type: task
Status: resolved
Blocked by: 78

## What to build

Распознавать пакет с внешними подключениями и применять общие правила [предупреждений](78-workbook-open-warnings.md) и [best-effort редактирования](../../excel-engine/issues/22-best-effort-edit-warnings.md). Не подключаться к источнику и не интерпретировать его содержимое.

## Проблема и воспроизведение

На `15f43f1` через установленный Python API. Добавить в XLSX `xl/connections.xml` с корнем `connections`, элементом `connection` с `dbPr`, типом содержимого `application/vnd.openxmlformats-officedocument.spreadsheetml.connections+xml` и внутренней связью Workbook типа `http://schemas.openxmlformats.org/officeDocument/2006/relationships/connections`. `open_read_bytes`, `open_edit_bytes`, `open_template_bytes` не выдают предупреждения. То же при `Target="custom/refs.xml"` с соответствующей частью и Override.

## Ожидаемое поведение и Acceptance criteria

- [x] Для корректных пакетов с обычным и нестандартным путём проверить все шесть вариантов открытия из path и bytes. Проверить использование поддержанного URI, ложную связь с похожим суффиксом, отключение предупреждений, ровно одно предупреждение по умолчанию и прежний контекст имени операции.
- [x] Проверить чтение значений, сохранность исходного объекта в edit при правке соседней ячейки, ZIP/XML и повторное открытие, а также сочетание с уже распознаваемыми объектами. Не выводить детали подключения в диагностику и не добавлять публичного API.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `fb9f6a7` повторил отказ для обоих путей и всех трёх
методов открытия из bytes. В первом тесте `open_read_bytes` получил 0 предупреждений
вместо 1. Детектор проверял только префиксы имён ZIP, включая `xl/externalLinks/`.

OOXML-адаптер теперь находит прямую внутреннюю связь Workbook типа `connections`
по URI Transitional или Strict и проверяет наличие целевой части. Содержимое
`dbPr` для этого не требуется. Публичный API и текст предупреждения не менялись.
Отдельный тест воспроизвёл ложное предупреждение при вложенной связи в первом
варианте исправления. Общий разбор связей Workbook исключил это срабатывание.

На `33dd68d` при `Target="CUSTOM/refs.xml"` и части `xl/custom/refs.xml`
все шесть способов открытия пропустили предупреждение. Семь регрессионных
проверок воспроизвели ошибку. Адаптер теперь сверяет нормализованные пути
с именами ZIP без учёта регистра ASCII. Тесты проверяют и обратный случай,
когда прописные буквы есть только в имени ZIP. При сохранении написание
обоих путей остаётся исходным.

После пересборки и установки wheel на CPython 3.14 прошли проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'test_open_unsupported_ooxml_warning or connections'` — 74 теста, включая 8 для различий регистра (`-k 'mixed-case and connections'`). Проверены шесть способов открытия для обоих путей, одно общее предупреждение с именем операции без данных подключения, сочетание с chart и drawing, отключение, чужой URI, внешняя и вложенная связи. Для сохранения без правок и двух сохранений после записи B1 сверены исходная часть, Override, связь, значения A1 и B1 и предупреждение при повторном открытии.
- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'worksheet_relationship or styles_part or test_open_load_limits or test_open_rejects_load_limit_excesses'` — 86 тестов.
- `target/ruxcel-check/bin/mypy --strict tests/e2e/installed/workbook.py`, `ruff-check`, `cargo fmt --manifest-path src/adapters/Cargo.toml -- --check` и `cargo clippy --manifest-path src/adapters/Cargo.toml --locked --offline --all-targets -- -D warnings` прошли.

Проверка сохранности относится к этим пакетам при best-effort edit.
В desktop Excel книги не открывались.
