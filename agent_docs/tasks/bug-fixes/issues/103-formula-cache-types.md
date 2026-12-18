# 103. Проверять тип кеша при создании Formula

Type: task
Status: resolved
Blocked by: 41

## What to build

Выполнить согласованное [решение о Formula](../../excel-engine/issues/47-public-api-decisions.md). Сохранять независимые правила для числового значения ячейки и кеша. Не менять публичные сигнатуры.

## Проблема и воспроизведение

На `851b823` через установленный Python API. Вызвать `Formula('=1', cached_value=Decimal('1.5'))`, повторить с `np.int64(5)` и `np.float32(0.5)`. Конструктор принимает эти значения как числа, хотя они не входят в контракт кеша. При передаче `float('nan')` ошибка указывает на write до вызова записи.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить отказ с TypeError для неподходящего типа кеша и ValueError для недопустимого числа. Ошибки должны указывать на конструктор Formula.
- [x] Сохранить отсутствие кеша, пустой и непустой текст, int, float, bool, ExcelError и обычные подклассы разрешённых типов. Сверить установленный API, XML и повторное открытие, проверить запись чисел в ячейки без изменения прежнего контракта.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На `da7ea1d` установленный конструктор передавал кеш общему преобразователю чисел с операцией `write`. Воспроизведены три лишних преобразования и неверный контекст ошибки NaN. Отдельно воспроизведено принятие объекта с подменённым `__class__` за `ExcelError`.

Теперь `Formula` проверяет тип кеша до преобразования числа и фактический тип `ExcelError`. Неподходящий тип даёт `TypeError`, недопустимое значение `int` или `float` даёт `ValueError`. Оба сообщения указывают на `Formula`. Сигнатуры и правила записи чисел в ячейки сохранены.

На CPython 3.14 сначала упали 12 проверок типов и чисел, затем отдельная проверка подмены типа. После каждого исправления выполнен `bash target/ruxcel-rebuild.sh`. Итоговая выборка прошла, 74 теста.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py --tb=line -k 'formula_rejects_invalid_cache or formula_rejects_spoofed_excel_error_cache or formula_cache_accepts_scalar_subclasses or preserves_formula_cache or formula_preserves_cached_value_states or numeric_scalars or numeric_alias or nonfinite_numbers or worksheet_writes_links_and_excel_errors'
```

Проверены допустимые кеши, подклассы, чтение до и после commit, ZIP/XML и повторное открытие. Дополнительно сверены `write(number=...)` с `Decimal`, `numpy.int64`, `numpy.float32` и кеш с `numpy.float64` (подкласс `float`) в XML и обоих режимах открытия. Прошли `cargo fmt -- --check` и `ruff-check`. В изменённых строках `mypy` замечаний не выдал. Десять ошибок в тестах Mapping переданы исполнителю B102.
