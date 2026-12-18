# 102. Принимать Mapping согласно аннотациям Python API

Type: task
Status: claimed
Blocked by: 60, 68

## What to build

Согласовать приём объектов Mapping в конструкторе TableSpec, его свойствах и Template.render с существующими аннотациями. Проверить остальные публичные точки приёма Mapping. Не сужать контракт до dict.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. Передать `MappingProxyType({'A':'sum'})` как totals в TableSpec, `UserDict({'A':'0.00'})` как column_formats либо `MappingProxyType({'x':'hi'})` в Template.render. Возникает TypeError, требующий dict, хотя `ruxcel.pyi` обещает Mapping.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить read-only и изменяемый Mapping, конструктор и свойства, подстановку, типизацию и сохранность snapshot. Проверить обычный dict, named_styles и смежные вызовы.
- [x] Проверить неверные типы, значения и ключи, исключения до изменения состояния, повторный вызов после ошибки. Не принимать последовательность пар как Mapping.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `d2db610` PyO3 требовал `dict` при извлечении `HashMap` в `TableSpec` и при чтении контекста и вложенных путей `Template`. В `named_styles` вызов `.items()` у списка пар давал `AttributeError`.

Теперь конструктор и сеттеры `TableSpec`, а также `Workbook.new`, `open_edit` и `open_edit_bytes` проверяют `Mapping`, ключи и значения до присваивания снимка. `Template.render` читает только нужные поля `root` и `item`. Отсутствующий путь и передача Mapping вместо коллекции строк дают `ValueError`. Последовательность пар вместо Mapping вызывает `TypeError` с указанием операции. Аннотации API сохранены.

На CPython 3.14 после `bash target/ruxcel-rebuild.sh` прошли 138 проверок, включая 8 новых. Проверены `MappingProxyType`, `UserDict`, обычный `dict`, повторный вызов после ошибки, независимость снимков, bytes и XML новой и открытой книги.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'table_spec_mapping or template_mapping or named_style or table_column_format or table_writes_all_totals_functions or table_creation_reports_operation or template_renders or template_repeats_rows or template_interpolates or template_missing_scalar or template_formula or template_rejects_bad_markers'
```

Для установленного wheel mypy и pyright подтвердили все ожидаемые позиции ошибок в `tests/e2e/typecheck/invalid.py` и приняли `valid.py`. Прошли `ruff-check`, `cargo fmt -- --check` и `cargo clippy --locked --offline --lib -- -D warnings`. Отдельно проверены `ChainMap`, пропущенный ключ `defaultdict`, игнорирование лишнего значения, подстановка в Formula и её cache.
