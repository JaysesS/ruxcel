# 78. Предупреждать о неподдерживаемых частях при каждом способе открытия

Type: task
Status: resolved
Blocked by: none

## What to build

Использовать существующую проверку неподдерживаемых объектов для read, edit и template с верным именем операции и тем же OpenOptions.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. Добавить в обычную книгу `xl/charts/chart1.xml`, как в существующей проверке OpenOptions. `open_read_bytes` не выдаёт предупреждение. При `open_template_bytes` текст называет `open_edit`. См. [матрицу scope](../../excel-engine/spec.md#матрица-scope-и-приёмки).

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить path и bytes во всех трёх режимах с предупреждением по умолчанию и явным отключением. Имя операции должно соответствовать вызову. Исключить повторное предупреждение при одном открытии.
- [x] Проверить обычную книгу без предупреждения и сохранность поддержанных данных, не расширять перечень поддерживаемых видов XLSX и не менять streaming.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `1324a7c` проверка `test_open_unsupported_ooxml_warning` выявила 5 отказов из 18. Оба метода чтения игнорировали признак неподдерживаемых частей. Для остальных методов предупреждение всегда называло `open_edit`.

В `src/lib.rs` все шесть методов используют общий `open_session`. После успешного открытия он учитывает существующий признак и `OpenOptions`, выдаёт одно `UserWarning` с именем вызванного метода, включая суффикс `_bytes`. Префиксы `OSError`, список неподдерживаемых частей и streaming сохранены.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошли проверки

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k open_unsupported_ooxml_warning` — 30 passed на сборке `172e6a5` после ревью. Для path и bytes во всех режимах проверено ровно одно предупреждение для chart и drawing по отдельности и вместе. Проверены отключение предупреждения, обычная книга и значение A1, в том числе после render.
- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py` — 1726 passed до расширения выборки при ревью.
- `cargo fmt --check`, `cargo clippy --locked --offline --all-targets -- -D warnings` и `target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py` прошли.
