# 90. Проверять группы Formula при объединении ячеек

Type: task
Status: claimed
Blocked by: 37, 56

## What to build

До очистки неякорных ячеек при merge проверить группы формул. Оставшиеся участники shared должны сохранять самостоятельные выражения и кеши. Учитывать существующую защиту array и spill.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. На Report в A1 записать 1, в B1 создать `<f ref="B1:B2" t="shared" si="0">C1+1</f>`, в B2 — `<f t="shared" si="0"/>`. Открыть для правки, выполнить `merge('A1:B1')`. Полученный XLSX не открывается из-за B2 без anchor. У частичной группы array операция также может нарушить защиту.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить удаление anchor и follower для shared, сохранение формулы в верхней левой ячейке merge. Сверить XML, ссылки, повторное открытие, независимость от чтения перед операцией.
- [x] Не допустить частичное изменение legacy array и недопустимое изменение spill. Проверить атомарность, в том числе очистку нескольких ячеек и смежные операции.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

До исправления все 6 вариантов `merge_materializes_surviving_shared_formula` на установленной сборке `5225e86` оставляли в XML ссылку на shared-группу. При удалении B1 в B2 оставалось пустое выражение без anchor. Прямое удаление ячеек при merge обходило проверку групп Formula и запись самостоятельных формул.

`Worksheet.merge` и `Range.merge` загружают индекс групп и проверяют все очищаемые ячейки до удаления данных. Верхняя левая ячейка сохраняется. Очистка использует разреженный путь `Range.clear`. Для каждой затронутой группы учитывается весь участок пересечения. Можно убрать целую legacy array или только anchor spill. В последнем случае результаты вне merge теряют значения и сохраняют стили. Любое частичное удаление legacy array либо прямое удаление результата spill завершается `ValueError`.

Проверены выражения и кеши shared до и после `commit()`, независимость от предварительного чтения, XML, связи пакета и повторное открытие. При отказе проверены неизменность XML, соседней группы, отложенных значений, стилей и дальнейшая защита ячеек. Также проверены позиции без XML-ячейки и запись после unmerge.

- После `bash target/ruxcel-rebuild.sh` все 6 исходных вариантов прошли. В расширенной выборке `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'merge or formula_group or shared_formula or spill or array_formula or range_clear'` прошли 124 теста, включая 18 новых.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline operations::tests` — 12 тестов прошли.
- Прошли `cargo fmt -- --check` для основного и domain crates, `cargo clippy --locked --offline --all-targets -- -D warnings`, `ruff-check` через pre-commit для установленного набора тестов и `mypy scripts/*.py` для трёх файлов.
