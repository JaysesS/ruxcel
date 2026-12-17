# 75. Поддержать Formula и её cache при заполнении диапазона

Type: task
Status: resolved
Blocked by: 17, 28, 41

## What to build

Передавать значение Formula вместе с признаком наличия и содержимым cache каждой ячейке диапазона. Как у других scalar fill, повторять одно и то же значение. Не пересчитывать формулы и не сдвигать ссылки.

## Проблема и воспроизведение

На `39f0868` через установленный Python API. `sheet.fill_range('A1:A2', value=Formula('=1+1', 2))` и `sheet.range('A1:A2').fill(...)` дают `TypeError` об ожидаемом числе. При этом оба публичных метода объявляют `_Scalar`, а `write_matrix` принимает такой же объект.

## Ожидаемое поведение и Acceptance criteria

- [x] Через оба метода проверить в новой и открытой книге идентичные expression, число, отсутствие cache, пустую строку и другие поддержанные типы cache до и после commit, в XML и при повторном открытии.
- [x] При пересечениях не терять последнюю запись и не оставлять прежний cache после очистки или замены. Сохранить проверку предела fill, атомарность, защиту заголовков и групп Formula.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `5546d58` тест `test_fill_preserves_formula_cache` воспроизвёл
`TypeError: fill_range: Report!A1:A2: expected a numeric value`. Оба метода
теперь разбирают scalar через тот же адаптер, что и `write_matrix`.
`WriteBlock::Fill` хранит один экземпляр значения и необязательного cache.
При материализации каждая ячейка получает то же выражение и cache без сдвига ссылок.

После `bash target/ruxcel-rebuild.sh` на CPython 3.14 прошёл 91 тест
установленного пакета. Также прошёл один тест domain.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'fill or formula_cache or formula_groups_reject or batch_rejects_table_header or nonfinite_numbers or numeric_scalars or worksheet_batch_writes_common_scalar_values'
cargo test --manifest-path src/domain/Cargo.toml --locked --offline materializes_fill_as_all_cells
```

Для новой и открытой Workbook проверены оба метода, восемь вариантов cache,
чтение до и после `commit()`, XML и повторное открытие, пересечения, замена,
очистка и отказ при превышении лимита, правке заголовков и итогов Table,
array и spill. Исходный пример дополнительно проверен через `to_bytes()`
без предварительного чтения и `commit()`. Ruff, `cargo fmt` и Clippy
с `-D warnings` для основного crate и domain прошли.
