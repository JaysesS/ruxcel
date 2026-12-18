# 79. Проверять длину выражения Formula до изменения книги

Type: task
Status: claimed
Blocked by: 30, 47, 75

## What to build

На всех путях записи новых выражений проверять длину до изменения Workbook. Для проверки границы использовать 8 192 символа самого выражения, без начального маркера `=` публичного API. Такой способ подсчёта выбран для проверки сохраняемого выражения, его нужно описать в Answer. Не обрезать Formula, не вычислять cache и не отбрасывать чужие исходные данные при чтении.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. Создать `expr='='+'+'.join(['1']*4097)` с 8 193 символами выражения. Вызовы `write('A1', formula=expr)`, `write_matrix` с Formula и подстановка в шаблон сохраняют всё выражение. Проверка размера Formula, требуемая [E50](../../excel-engine/issues/50-code-acceptance.md), отсутствует.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить выражения ровно на границе и за ней для строковой записи, Formula с cache, batch, заполнения и Template. Считать символы, а не байты UTF-8. Сверить получение нового выражения при сдвиге ссылок и создании итогов Table.
- [x] За пределом дать ValueError с указанием операции и доступными координатами до частичной записи. Проверить атомарность, новую книгу и открытую, cache, ZIP/XML, повторное открытие, нетронутые исходные формулы и stubs. Не писать новый парсер выражений.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

До исправления на базе `1683152` запись 8 193 символов заменяла данные без ошибки. Проверка в `domain::formulas` исключает ровно один необязательный начальный `=` как маркер публичного API и считает Unicode-символы тела через Rust `chars()`. 8 192 допустимы, с 8 193 операция выдаёт `ValueError` с именем операции, листом и адресом или диапазоном. Для batch указан начальный адрес вызова.

Проверка действует до записи значения, стиля и cache через `write`, row/column/matrix и оба варианта fill. Для Template проверяется конечная подстановка, включая экранирование кавычек. Для `insert_rows` и вставки заголовка через `add_table` проверяются только изменившиеся выражения. Новые `SUBTOTAL` готовятся и проверяются после экранирования заголовков до изменения Table. Прежние итоги и исходные выражения, в том числе длиннее лимита, сохраняются при чтении, несвязанных правках и render. Конструктор Formula, сигнатуры и семантика cache сохранены.

Проверки установленного wheel CPython 3.14 после `bash target/ruxcel-rebuild.sh`:

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'formula_length'` — 44 passed. Новая и открытая книга, отказ без частичных изменений, cache, Unicode, сдвиг A9 → A10, итоги, XML и повторное открытие.
- Тот же pytest с `-k 'formula or insert_rows or apply_spec or add_table or totals or template_checks_references_after_substitution'` — 500 passed, включая эти 44.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline --lib -- formulas inserting_rows` — 10 passed. В корне и для `src/domain`, `src/application` прошли `cargo fmt -- --check` и `cargo clippy --locked --offline --all-targets -- -D warnings`. Прошли Ruff и `mypy ruxcel.pyi`. Проверены совпадение установленного stub с `ruxcel.pyi` и docstrings Formula и Worksheet.write.
