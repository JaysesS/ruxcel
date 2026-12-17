# 31. Сохранить межлистовые ссылки после вставки в открытой книге

Type: task
Status: claimed
Blocked by: none

## What to build

В открытой Workbook сохранить обновлённые ссылки на сдвинутые строки,
в том числе в исходных Formula на листах без прямых правок.

## Воспроизведение

Сохранить Workbook с числом в `Report!A2` и формулой `=Report!A2`
в `Other!A1`. Выполнить `open_edit_bytes`, вставить строку перед второй
на Report. Не перезаписывать Other вручную.

Статика `6dfa5e9`. Domain переписывает Formula всех листов. Патчер
обновляет исходные Formula на листе вставки и отдельно явные patches.
Ожидаемый сбой — в IR ссылка на A3, а в XML другого листа всё ещё A2.
Сначала подтвердить публичным тестом. [13](13-open-edit-insert-rows.md)
проверяла один лист. Стили — [отдельный случай](38-insert-source-style.md).

## Acceptance criteria

- [x] Сразу после вставки, в XML и после двух сохранений `Other!A1` ссылается
  на `Report!A3`. Независимая Formula на третьем листе не меняется.
- [x] Проверить одновременные исходные и изменённые Formula, повторную вставку
  с commit, отказ без частичных правок и отсутствие dangling relationships.

## Comments

## Answer

На установленной сборке до исправления `Other!A1` сразу после вставки
содержала `=Report!A3`, но в XML и после открытия оставалась `=Report!A2`.
Патчер обновлял исходные Formula только на листе вставки.

Теперь domain возвращает координаты изменённых Formula всех листов.
После успешной вставки Workbook переносит итоговые значения в patches,
сохраняя и отсутствие cache. Затронутая shared group разворачивается
в отдельные Formula. У array и spill сохраняются атрибуты группы.
Отдельный тест domain проверяет разреженную группу без записи в пропуски.

Пять новых installed E2E проверяют оба сохранения, независимый третий лист,
исходную, изменённую и новую Formula, cache, повторную вставку с `commit()`,
shared и array Formula, отказ при выходе ссылки за границу листа. Для каждого
результата проверены XML, relationships и повторное открытие.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'insert_rows or formula_group or shared_formula or formula_preserves_cached_value_states'` — 46 passed.
- `cargo test --offline --locked --manifest-path src/domain/Cargo.toml inserting_rows` — 2 passed.
- `cargo fmt -- --check` в корне, domain и adapters, `cargo clippy --locked --offline --all-targets -- -D warnings`, `uv run mypy scripts/*.py` — без ошибок.
