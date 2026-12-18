# 77. Запрашивать пересчёт формул после edit и render

Type: task
Status: resolved
Blocked by: none

## What to build

При сохранении изменённой или сгенерированной Workbook запрашивать пересчёт при открытии в Excel по [решению Excel Engine](../../excel-engine/spec.md#implementation-decisions). Не вычислять и не заменять cache.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. Сохранить `Report!A1='{{ root.n }}'`, `B1=Formula('=A1+1',42)`. Указать в `xl/workbook.xml` `calcPr` с `fullCalcOnLoad='0'` и `forceFullCalc='0'` либо удалить `calcPr`. После записи числа 10 в A1 через `open_edit_bytes` или `open_template_bytes(...).render({'n':10})` формула и cache 42 остаются. Запрос пересчёта по-прежнему выключен или отсутствует.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить новый writer и patch для изменения значения, формулы, структурной правки и Template.render. Проверить отсутствующий и выключенный calcPr, повторное сохранение и открытие, независимый разбор XML.
- [x] Не дублировать calcPr и не портить порядок элементов, пространства имён, прочие настройки расчёта, cache, Pivot и соседние части. Проверить сохранность неизменённого исходника при no-op. Фактический пересчёт оставить для desktop Excel.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `adda0a7` тест изменения числа воспроизвёл `fullCalcOnLoad="0"` после save.
Новый writer уже задавал `fullCalcOnLoad="1"`. Патчер правил `xl/workbook.xml`
только при добавлении листа или удалении Pivot cache и не обновлял `calcPr`.

После правок патчер выставляет только `fullCalcOnLoad="1"` в прямом дочернем
`calcPr` либо вставляет его в пространстве имён Workbook с учётом порядка OOXML.
Сохраняются `calcMode`, `calcId`, `forceFullCalc`, выражение и исходный cache.
Для определения правок используются данные патчера, сохраняемые после `commit()`,
и явный признак для изменений размеров, merge и областей Link. По
[контракту](../../excel-engine/spec.md#implementation-decisions) каждый результат
`Template.render` считается сгенерированной Workbook, включая шаблон без подстановок.
При обычном открытии и сохранении без правок проверено равенство содержимого всех
ZIP parts на примерах с отсутствующим и выключенным `calcPr`.

После пересборки установленного wheel (`bash target/ruxcel-rebuild.sh`) прошли
24 случая `-k recalculation`, включая независимую проверку XML, Pivot,
relationships и повторное сохранение. Вместе со смежными случаями прошли 98
тестов следующей выборки.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'recalculation or write_preserves_formula_cache or open_edit_insert_rows_preserves_dependent_formula or open_edit_add_worksheet or pivot or no_op or worksheet_merges or clear_keeps_both_parts_of_range_hyperlink'
```

Прошли `cargo test --manifest-path src/adapters/Cargo.toml --locked --offline --lib`
(21 тест), `cargo fmt --check` и `cargo clippy --locked --offline --all-targets -- -D warnings`
для корневого crate и adapters, `pre-commit run ruff-check --files tests/e2e/installed/workbook.py`.
Фактический пересчёт при открытии в desktop Excel не проверялся.

### Исправление по ревью

На `01a0902` при `ma&#105;n` в URI пространства имён патчер дублировал `calcPr`,
а при `ma&#x69;n` у `extLst` вставлял `calcPr` после него. Теперь URI сравниваются
после раскрытия XML character references. Исходный `xmlns` сохраняется. Проверены
также Strict Workbook и добавление листа без повторного экранирования URI.

No-op означает открытие и сохранение без правок. Явные вызовы `freeze_panes(0, 0)`
без закреплений и `write_row` с прежними значениями запрашивают пересчёт.

После пересборки прошли 28 тестов `-k recalculation`, 216 тестов предыдущей
расширенной выборки с добавлением `or namespace or prefixed or load_limit` и 76
тестов `-k 'depth_limit or content_type'`. Повторно прошли 21 тест adapters,
fmt, clippy и Ruff по указанным выше командам.
