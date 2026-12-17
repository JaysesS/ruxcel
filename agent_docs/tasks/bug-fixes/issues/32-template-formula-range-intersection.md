# 32. Template пропускает ссылки на диапазон повторяемых строк

Type: task
Status: claimed
Blocked by: none

## What to build

Template отклоняет Formula, если её диапазон затрагивает хотя бы одну строку
повторяемого блока, включая полное перекрытие блока.

## Воспроизведение

На Data разместить Repeating rows с markers в A3 и A5 и полем в A4.
На Other записать `=SUM(Data!A1:A7)`. Render с двумя элементами должен
завершиться `ValueError`, поскольку Formula затрагивает строки блока.

На `6dfa5e9` в domain проверены листы «Лист», Data и Other в этом порядке.
Для Formula на Other и блока Data в строках 3–5 проверка не видит пересечений
с `=SUM(Data!A1:A7)` и `=SUM(Data!A1:A4)`. Прямая ссылка `=Data!A3`
распознаётся. Render использует этот результат. Публичный сценарий ещё
не запускался.

## Acceptance criteria

- [x] Охватывающий, частично пересекающий и граничный диапазоны определяются
  с учётом листа обоих концов, absolute/mixed и quoted references.
- [x] Диапазон другого листа, непересекающийся диапазон и текст внутри
  Excel string literal не дают ложного отказа.
- [x] В Python проверены отказ без изменения Template и корректный контроль
  через новую и открытую Workbook, включая повторный render.

## Comments

## Answer

На установленной сборке `fd1d752` оба варианта Workbook пропустили
`=SUM(Data!A1:A7)` без `ValueError`. Проверка читала два адреса независимо,
теряла лист второго адреса и не учитывала строки между концами. В отдельном
сканере также воспроизведены ложный отказ на столбце Table `Q4` и panic на UTF-8.

Template использует общий разбор A1 с `insert_rows`. На одном листе проверяется
весь интервал, включая markers и обратный порядок. Отдельные ссылки на разных
листах проверяются независимо. Для Template поиск продолжается после конструкций,
при которых `insert_rows` по-прежнему отклоняет сдвиг. Строковые литералы и
structured references пропускаются.

- После `bash target/ruxcel-rebuild.sh` команда
  `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'template or insert_rows'`
  прошла 79 проверок. В 24 новых случаях проверены повторный отказ и исходные
  данные, независимые render, повторное открытие bytes, XML Formula и связи ZIP.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline formulas::tests`
  прошёл 6 проверок. Прошли `cargo fmt -- --check`, rustfmt обоих изменённых
  файлов и mypy для двух файлов scripts.
- Дополнительные проверки отдельных crates выявили прежние замечания вне
  задачи в `src/application/workbook_service.rs` (форматирование) и
  `src/domain/operations.rs:133` (Clippy `type_complexity` с `-D warnings`).
