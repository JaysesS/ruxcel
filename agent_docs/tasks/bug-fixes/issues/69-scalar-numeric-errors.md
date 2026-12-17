# 69. Согласовать ошибки числовых scalar и контекст отказа

Type: task
Status: resolved
Blocked by: 62

## What to build

Соблюдать проверку числовых значений из контракта scalar и исключений. Не подменять тип аргумента его строковым представлением и не изменять ограничения интерпретатора. Сохранить число значащих цифр при валидации, корректные числа, Blank, текст в batch и отказ для bool в числовых aliases.

## Проблема и воспроизведение

На `dc554e1` через установленный Python API. На листе `Report` вызвать `write('C3', money=float('nan'))`. У `ValueError` нет листа и адреса. Для `Decimal('sNaN')` и `Decimal('NaN1')` прямой `write` и `write_row` дают `TypeError` вместо `ValueError`. На CPython с обычным пределом преобразования в строку для `10**4301+1` теряется и операция. Передача строки `'123'` в `money` даёт число, хотя числовой alias требует числовое значение. Воспроизведено после [62](62-nullable-semantic-values.md).

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить `number`, `money`, `percent` и batch/fill для `int`, `float`, `Decimal`. Для NaN, включая сигнальный и с payload, бесконечности и превышения точности ожидать `ValueError`. Проверить операцию, лист, адрес или диапазон и отсутствие изменений при отказе.
- [x] Отклонять неподходящий тип числового alias с `TypeError`, не менять обычный текст в batch. Сопоставить типизацию и документацию с поддержкой Decimal. Не изменять сигнатуры, лимиты и правила форматов. Сравнить новую и открытую Workbook, commit и повторное открытие, XML.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленном wheel воспроизведены потеря контекста, неверный класс
ошибки для Decimal NaN и запись строки как числа. Вызов `str(value)` также
позволял переопределённому `__str__` у подклассов int, float и Decimal
подменить значение. Теперь PyO3 проверяет тип и использует представление
базового числового типа до округления до f64. Для Decimal отдельно
проверяется конечность. Ошибки чисел содержат операцию, лист и адрес
или диапазон. Лимит CPython не меняется. Типы и справка в `ruxcel.pyi`
включают Decimal для трёх числовых aliases и batch/fill.

Проверены новая и открытая Workbook, значения и стили после отказа,
до и после `commit()`, повторное чтение bytes, ZIP/XML, числовые scalar
NumPy и прежняя обработка Blank, текста и bool.

- Установленный wheel CPython 3.14, 74 passed после пересборки через
  `bash target/ruxcel-rebuild.sh`.

  ```bash
  target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'nonfinite_numbers or numeric_alias_rejects or numeric_scalars or worksheet_writes_number or defaults_format_semantic or write_uses_semantic or repeated_number_write or nullable_alias or missing_value or worksheet_batch or numpy or write_preserves_formula_cache or template_missing_scalar or template_renders_scalar'
  ```

- Без загруженного NumPy отдельно проверены 18 отказов трёх aliases,
  исходное значение ячейки и неизменный предел CPython 4300.
- mypy и pyright приняли `tests/e2e/typecheck/valid.py` с восемью вызовами
  для Decimal и нашли все 21 ожидаемую ошибку в `invalid.py`. Прошли
  `mypy --strict ruxcel.pyi`, Ruff, `cargo fmt -- --check` и
  `cargo clippy --locked --offline --lib -- -D warnings`.
- Дополнительный `mypy --strict tests/e2e/installed/workbook.py` выявил
  29 ошибок вне изменённых строк, столько же было в файле из `517bc94`.
  Каталог tests исключён из обычной проверки mypy.

### После ревью 0134b22

Подтверждена потеря данных при записи `Decimal("1e-500")` как нуля и
`Decimal("1.23456789012345e-321")` как `1.235e-321`. Для нулевого или
субнормального результата преобразования в f64 проверяется, восстановит ли
его краткая десятичная запись исходный Decimal. При потере цифр операция
завершается ValueError с контекстом до изменения листа. Представимые малые
значения и нули с большими показателями проверены в XML и после открытия.

Воспроизведены подмена числового типа строки через `__class__` и подмена
значения подкласса NumPy через `dtype.type`. Проверяется наследование
фактического типа, а NumPy определяет dtype по этому типу.

После пересборки wheel повторена команда выше с заменой `numeric_alias_rejects`
на `numeric_alias` для охвата новых случаев. Прошли 84 теста, Ruff,
`mypy --strict ruxcel.pyi tests/e2e/typecheck/valid.py`, rustfmt и Clippy.
Дополнительный строгий mypy для `workbook.py` по-прежнему сообщает о 29
ошибках вне изменённых строк.
