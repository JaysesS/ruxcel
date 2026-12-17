# 31. Сохранить межлистовые ссылки после вставки в открытой книге

Type: task
Status: resolved
Blocked by: 56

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

Ревью `fd1d752` через установленный API выявило три дополнительных случая.

- При shared ref A1:A4 с anchor `=Report!A1`, числом в A2, пропуском
  в A3 и follower с тем же si только в A4 вставка в Report подменяет
  число и пропуск формулами. Reader разворачивает весь ref, хотя
  материализовать нужно только реальные ячейки shared группы.
  Проверить обычный ввод и XML после вставки, включая две формы тега f.
- В группе A1:A2 без v заменить A1 числом, выполнить commit и вставить
  вторую строку Report. У A2 не должен появляться фиктивный кеш 0.
- При обновлении array formula со связанным префиксом пространства имён
  `<x:f ... t="array" ref="A1:A2">Report!A2</x:f>` проверять локальное имя
  и сохранять префикс. Сейчас при сохранении получаем invalid array formula.
- Обычная Formula в ячейке с префиксом пространства имён `<m:c r="A1">`
  после вставки оставляет старую m:c и добавляет вторую c с тем же адресом.
  Проверить единственность ячейки в XML, в том числе с префиксом у тега f.

Финальную проверку раскрытия ссылок внутри исходной shared Formula провести
после [56](56-shared-formula-relative-references.md).

Второй раунд `dcdbaa8`. В XML полностью префиксного Worksheet без
пространства имён по умолчанию замена `m:c` на `c` лишает c, f и v
пространства SpreadsheetML. Сверить элементы в XML по полному QName.
При сдвиге hyperlink с `ref="A2" location="Other!A1" tooltip='Say "yes"'`
замена кавычек вокруг tooltip порождает невалидный XML. Сохранить экранирование
всех прочих атрибутов при обновлении ссылки.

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

### После ревью fd1d752

На сборке `6cb7e98` воспроизведены четыре случая из Comments. Reader
собирает участников shared group по `si` для обеих форм тега `f`. Domain
использует эти адреса при сдвиге и распускании группы. Число и пропуск
внутри `ref` сохраняются. После замены anchor числом у исходной Formula
без cache не появляется `<v>0</v>`.

Патчер находит ячейки и формулы по локальному имени XML и сохраняет
префикс array Formula. В XML остаётся одна ячейка с обновлённой ссылкой
как после вставки в Report, так и после следующей вставки в Other.
Проверены `m:c` с `f` и `m:f`, повторное открытие и relationships.

После пересборки прошли проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'insert_rows or formula_group or shared_formula or formula_preserves_cached_value_states or open_edit'` — 108 passed, включая 11 по `open_edit_insert_rows`.
- `cargo test --offline --locked --manifest-path src/domain/Cargo.toml inserting_rows` — 2 passed.
- `cargo test --offline --locked --manifest-path src/adapters/Cargo.toml reads_shared_formula_groups_without_python` — 1 passed.
- `cargo fmt -- --check` в корне, domain и adapters, `cargo clippy --locked --offline --all-targets -- -D warnings`, `uv run mypy scripts/*.py` — без ошибок.

### После ревью dcdbaa8

На сборке `d3dd15d` подтверждены оба замечания. В полностью префиксном
Worksheet заменённые ячейки лишались пространства имён. Теперь патчер
разрешает префикс исходной ячейки и задаёт её пространство имён по умолчанию
для замены. В XML сверены полные QName элементов `c`, `f`, `v`, `is` и `t`.

При переносе hyperlink на A3 двойные кавычки в `tooltip` нарушали XML.
Патчер экранирует их и сохраняет существующие XML-сущности в атрибутах.
Проверены `location`, `tooltip`, `display`, relationships и повторное открытие.

После `bash target/ruxcel-rebuild.sh` прошли 114 тестов по той же выборке
`insert_rows or formula_group or shared_formula or formula_preserves_cached_value_states or open_edit`,
из них 13 по `open_edit_insert_rows`. Прошли `cargo fmt --manifest-path src/adapters/Cargo.toml -- --check`,
`cargo clippy --locked --offline --all-targets -- -D warnings` и `uv run mypy scripts/*.py`.

Финальная проверка перевода относительных ссылок остаётся за [56](56-shared-formula-relative-references.md).
