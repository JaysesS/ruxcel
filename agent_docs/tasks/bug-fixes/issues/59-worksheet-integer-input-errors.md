# 59. Согласовать ошибки числовых границ Worksheet и BatchConfig

Type: task
Status: resolved
Blocked by: 48

## What to build

Возвращать `ValueError` для целого вне допустимого диапазона и `TypeError` для неверного типа до любых изменений. Сохранить публичные сигнатуры, значения по умолчанию и согласованные допустимые границы.

## Проблема и воспроизведение

На `facc0fa` через установленный Python API. Передать `-1` и `2**80` в `set_row_height`, `row_height`, `insert_rows` (строка и count), `freeze_panes` (число строк) и `BatchConfig` (batch_size). До проверки библиотекой PyO3 возвращает `OverflowError` вместо ошибки публичного контракта. Также проверить `columns`, `start_row` и строку за последней допустимой. Загрузка с LoadLimits и её отрицательные значения проверяются в [Excel Engine 49](../../excel-engine/issues/49-enforce-streaming-limits.md).

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить `-1`, ноль с учётом смысла параметра, `2**80`, допустимые границы, строку 1048577 и неверный тип через установленный API. Для `BatchConfig` не вводить новый произвольный предел batch_size.
- [x] Для ошибок указывать операцию и доступный контекст, проверить неизменность ячеек и layout после отказа в памяти и в XLSX.
- [x] Не менять сигнатуру или момент отказа `scan_batches`. Согласовать описания и проверки типов для затронутых методов.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

При проверке границ столбцов через установленный API подтверждено, что
`set_column_width("A0", 35)` и `set_column_width("A1", 35)` меняют ширину A.
`column_width` и `BatchConfig(start_column=...)` / `BatchConfig(end_column=...)`
тоже принимают эти адреса за имя столбца. Для `XFE` выводится ошибочное
`cell: invalid address: XFE1`. Включить в B59 общий разбор имени столбца
для этих четырёх аргументов с указанием операции, параметра и имени листа
для Worksheet. Сохранить регистр A–XFD и `start_column=None`.

## Answer

На установленной сборке до исправления PyO3 при преобразовании восьми
аргументов в `usize` выдавал `OverflowError` для `-1` и `2**80` ещё до
проверок библиотеки. `BatchConfig` принимал `start_row=1048577`.
Добавление «1» к имени столбца перед разбором адреса превращало `A0`
и `A1` в допустимые адреса `A01` и `A11`.

Теперь binding сообщает `ValueError` для выхода за границы и `TypeError`
для неверного типа, включая `bool` в целочисленных параметрах. Сообщения
указывают операцию и аргумент, для Worksheet также лист. Проверка
`start_row` ограничена строками листа, а `batch_size` принимает весь
положительный диапазон `usize`. Единый разбор имени столбца в domain
проверяет только заглавные A–XFD. Для `start_column=None` сохраняется A.
Проверены неизменность данных и layout в памяти, после сохранения и
повторного открытия, а также строки, ячейки, размеры и панели в XML.
`scan_batches` и `LoadLimits` не менялись.

Проверки на CPython 3.14 после пересборки и установки wheel:

- `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'worksheet_rejects_invalid_integer_without_changes or worksheet_rejects_zero_row_and_count or worksheet_accepts_last_row_for_insertion_and_height or batch_config or freeze_panes or insert_rows or scan_batches or open_edit_adds_layout_row or column_width or invalid_address'` — 242 passed.
- `cargo test --manifest-path src/domain/Cargo.toml --locked --offline limits::tests` — 2 passed.
- `inspect.signature` — восемь сигнатур сохранены. mypy и Pyright приняли
  `valid.py` и отклонили все 16 примеров в `invalid.py`, включая 12 новых.
  Проверка `bool` выполняется во время вызова, так как для типизаторов это подтип `int`.
- `cargo fmt` для binding и domain, `cargo clippy --locked --offline --lib -- -D warnings`,
  Ruff и `scripts/check_api_docstrings.py` прошли.

### После ревью ce7e99d

Прежняя проверка типов оставалась зелёной, если в копии `invalid.py` исправить
`set_row_height("1", 10)` на `set_row_height(1, 10)`. Теперь каждый типизатор
проверяет оба файла одним запуском. Множество пар «файл, строка ошибки»
должно совпасть со строками всех самостоятельных вызовов в `invalid.py`.
После B62 это 21 вызов. В `valid.py` ошибок быть не должно.

Локальная проверка на установленном wheel без новой сборки:

```bash
PATH="$PWD/target/ruxcel-check/bin:$PATH" target/ruxcel-check/bin/python -B - <<'PY'
import runpy
import sys
import tempfile
from pathlib import Path

tests = runpy.run_path("tests/e2e/test_installed_typing.py")
check = tests["test_installed_package_has_a_checked_typing_contract"]
with tempfile.TemporaryDirectory(dir="target") as tmp:
    for checker in ("mypy", "pyright"):
        check(Path(sys.executable), Path(tmp).absolute(), checker)
PY
```

Оба типизатора прошли проверку. После подстановки допустимого аргумента
в копии оба теста упали. Дополнительно из реального JSON каждого типизатора
поочерёдно исключали диагностику одной строки, тест поймал 21 из 21 пропусков
для каждого. Строгий mypy для теста и Ruff прошли.

В двух сценариях `BatchConfig` для крайних столбцов и последней строки
добавлены проверка связей XLSX и сверка значения с `open_read_bytes`.
Оба теста теперь ловят подмену цели связи на отсутствующий part.
`target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'batch_config or scan_batches'`
— 39 passed.

### Изоляция типизаторов после ревью 60f49d7

На `e09e0b2` проверка mypy для wheel прошла в чистом окружении и упала
при добавлении `MYPYPATH`, указывающего на временный каталог внутри
`target` с файлом `ruxcel.pyi` из одной строки `class Synthetic: ...`.
Дочерние процессы теперь получают только `PATH`, как в `tests/e2e/conftest.py`.

Через `runpy` на готовых установках `sdist0` и `wheel0` из
`target/release-test-hu0Qd1nJ/pytest-of-*/pytest-0/` прошли 8 из 8 проверок.
Для каждой установки mypy и Pyright запускались с указанным синтетическим
`MYPYPATH` и без него. Строгий mypy и Ruff для файла теста прошли.
