# 56. Сохранить функции и имена при раскрытии shared Formula

Type: task
Status: resolved
Blocked by: 30, 32, 46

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

После ревью `0505895` нужна проверка ложного имени C1 из расширения Workbook.
Проблема отнесена к разрешению листов в [46](46-absolute-package-targets.md).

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

### Проверка замечаний к `f19c8fc`

До исправления оба пути чтения превращали `SUM(Q1:Q2!B1)+\A1+B1`
в `SUM(Q2:Q2!B2)+\A2+B2`. Теперь сохраняются обе части 3D-имени и
defined name `\A1`, сдвигаются только адреса `B1`. После замены anchor
проверена запись этого выражения в XML. Для 3D-ссылок `insert_rows`
по-прежнему завершается ValueError.

Воспроизведены отказ открытия из-за `xm:f` в conditional formatting и
пустой результат `scan_batches` на листе с префиксом пространства имён.
Чтение выражений, cache и RowBatch теперь учитывает путь
`worksheet/sheetData/row/c` и локальные имена элементов. После правки
shared Formula проверена сохранность правила conditional formatting.

Пустой или повторный anchor, отсутствующий либо неверный `si`, участник
без anchor или за пределами `ref` вызывают ошибку чтения. До исправления
вместо Formula мог возвращаться числовой cache. Оба пути чтения проверяют
участников относительно исходного anchor и сообщают операцию, Worksheet
и адрес при ошибке группы или выходе за границу. Пропуски в разреженных
группах допустимы.

После пересборки `-k 'shared_formula'` — 24 passed. Выборка
`-k 'shared or formula or insert_rows or template_rejects_range or template_checks_references or scan_batches'`
дала 148 passed и тот же известный отказ 40/41. Повторные проверки Rust
дали 8 и 2 passed. Прошли cargo fmt для domain и adapters, Ruff для
`tests/e2e/installed/workbook.py` и mypy для `scripts/*.py`.

### Проверка замечаний к `059bbf2`

Для shared Formula оба пути чтения проверяют имена локальных листов
при распознавании 3D-ссылок. В книге с единственным листом Report при
сдвиге вниз `C1:Report!D7` теперь даёт `C2:Report!D8`. Прежде первая
координата оставалась `C1`. Проверены также кавычки, реальные листы Q1
и Q2, квалификаторы внешней книги и XML после замены anchor.

Поддерживаемый порядок в Ruxcel требует, чтобы первым участником каждого
`si` на листе был anchor с `ref` и непустым выражением. Пробельное
выражение отклоняется. Оба reader сообщают адрес follower, встретившегося
до anchor, даже если его столбец вне выборки `scan_batches`. Пропуски
среди участников остаются допустимыми.

В `scan_batches` текст inline string читается из `c/is/t` и `c/is/r/t`.
Фонетические подсказки больше не добавляются к `東京`. Вложенный
`other:t` в расширении ячейки больше не превращает cache `0` в `09`
и число 7 в 79. Отдельное ограничение сохраняется при наличии `extLst`
внутри `c` — calamine отклоняет такой вход с OSError
`Expecting 'v, f, or is' node` в `open_read_bytes` и `open_edit_bytes`.

После пересборки `-k 'shared_formula or phonetic_hints'` — 34 passed.
Расширенная выборка с `scan_batches` выше дала 158 passed и прежний
отказ 40/41. Rust — 8 domain, 2 adapters и 1 тест
`cargo test --lib --locked --offline expands_shared_formula_references`
прошли. Проверены cargo fmt, Ruff и mypy для `scripts/*.py`.
