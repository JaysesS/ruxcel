# 95. Отклонять недопустимые в XML символы внешних ссылок

Type: task
Status: resolved
Blocked by: 63, 70

## What to build

Не допускать формирования невалидного XML при записи внешних гиперссылок. Сохранить обработку допустимых фрагментов, подписей и экранирования.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. Записать в A1 `Link('https://example.com/a\x01b','jump')` либо `Link('https://example.com/#p\x01','jump')`. Сохранение успешно, но XML листа или его связей не разбирается из-за U+0001. Затронуты и новая, и открытая книга.

## Ожидаемое поведение и Acceptance criteria

- [x] Новая и открытая книга, target и фрагмент, отдельная и пакетная запись. Отказывать с ValueError до изменения, сохраняя исходное значение и соседей.
- [x] Проверить разрешённые URL, независимый разбор всех XML и связей, повторное открытие и смежные пределы внутренних ссылок.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

При сохранении проверялись только внутренние ссылки. U+0001 во внешнем URL
попадал в `sheet1.xml.rels` или в `location` в `sheet1.xml`. Теперь при
преобразовании значения для записи адаптер OOXML проверяет весь внешний URL
с фрагментом. Ошибка `ValueError` содержит операцию, лист и адрес. Подпись,
конструктор `Link` и ограничения внутренних ссылок сохранены.

На установленной сборке до исправления 30 случаев не вызвали `ValueError`.
После `bash target/ruxcel-rebuild.sh` все 30 прошли. Проверены исходная ячейка
и соседняя ссылка сразу после отказа, после `commit()` и повторного открытия,
все XML и связи XLSX, допустимый фрагмент с `%01` и экранирование подписи.
Отдельно проверены 10 отказов для `write_row`, `write_column`, `fill_range`,
`Range.fill` и `Template.render` в новой и открытой книге.

Итоговая выборка из 115 тестов прошла, включая предел 2 080 символов.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'invalid_external_link_preserves_cells or link_round_trip or link_preserves_empty_fragment or replace_internal_link_with_text or template_renders_link_from_context or workbook_save_invalid_cell_preserves_target or workbook_save_cell_length_limits' --tb=short
cargo check --offline --locked --lib
cargo fmt -- --check
cargo fmt --manifest-path src/adapters/Cargo.toml -- --check
target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py
```

Повторное кодирование `%2F` в target новой книги воспроизводится и без
ошибочной записи. Это отдельная задача 104.
