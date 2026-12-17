# 56. Сохранить функции и имена при раскрытии shared Formula

Type: task
Status: claimed
Blocked by: 30, 32

## What to build

Сдвигать только распознанные относительные части A1 в shared Formula. Не изменять функции, имена таблиц и их столбцов, имена листов и литералы.

## Проблема и воспроизведение

На `fd1d752` через установленный Python API. В Other создать shared группу A1:A2 с anchor `LOG10(Report!A2)` и follower в A2 с тем же si. После `Report.insert_rows(2)` в A2 сохраняется `LOG11(Report!A4)`. При `Report!a2` у обеих ячеек выходит `Report!a3`, а `Report!A2+SUM(T[A2])` меняет имя столбца `T[A2]` на `T[A3]`.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить реальную shared Formula с функцией LOG10, lowercase, structured references, абсолютными и смешанными адресами в обеих осях, строковым литералом и quoted Unicode-именем листа. Учитывать ADR-0004.
- [x] Проверить исходное чтение и scan_batches, межлистовую вставку, повторное сохранение и открытие, независимую проверку формул в XML. Проверить границы без panic и выходов за пределы листа.
- [x] Согласовать распознавание A1 с [30](30-insert-row-reference-tokens.md) и [32](32-template-formula-range-intersection.md), исключить два расходящихся правила там, где грамматика совпадает.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `fd1d752` оба reader искажали выражения уже при чтении. Сдвиг вправо
менял `LOG10` на `LOH10`, а `Q2` в имени листа на `R2`. После вставки
сохранялись все три ошибки из воспроизведения. Отдельно выявлен panic в
`calamine::worksheet_formula` при раскрытии `A999999999999999999999999+B1`
и расхождение `cell.value` с `cell.formula` до чтения метаданных.

`translate_relative` использует разбор A1 из 30 и 32. Проверяются обе
границы каждой оси, сохраняются абсолютные координаты, имена и литералы.
Целые строки и столбцы сдвигаются при раскрытии shared Formula. Для
`insert_rows` остаётся отказ по ADR-0004. При выходе за границу чтение
пакета завершается OSError, итерация `scan_batches` — ValueError.

На листах с shared Formula OOXML reader читает все выражения сразу при
открытии. calamine больше не раскрывает их повторно. На остальных листах
выражения по-прежнему поставляет calamine. Метаданные групп загружаются
лениво, без перезаписи значений. Проверены обычная Formula с cache и Link
на том же листе, две записи после межлистовой вставки, повторное открытие
и независимая сверка ZIP/XML.

Проверки после `bash target/ruxcel-rebuild.sh`

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'shared_formula'` — 13 passed.
- Тот же pytest с `-k 'shared or formula or insert_rows or template_rejects_range or template_checks_references'` — 133 passed, 1 известный отказ 40/41 в `test_worksheet_round_trips_full_direct_style_and_formula_cache` из-за Calibri вместо Arial.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline formulas::` — 8 passed. `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline formula` — 2 passed.
- `cargo fmt -- --check` для обеих crates и `uv run mypy scripts/*.py` прошли. Отдельный `cargo clippy --all-targets -- -D warnings` для этих crates сообщает о прежних `type_complexity` и `useless_conversion` вне правок.
