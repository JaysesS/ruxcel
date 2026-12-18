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

При итоговой проверке `write_dataframe("B2", pyarrow.table({"v": [value]}))`
на листе `Report` возвращает ValueError без листа и адреса. Воспроизведено
для `float("inf")`, `1000000000000001` и `Decimal("1000000000000001")`.
Контекст отказа нужен и для числовых значений DataFrame.

При ревью `9fd4801` в pandas DataFrame с `[1, value]` обнаружена замена
`float("nan")`, `Decimal("NaN1")` и `Decimal("sNaN")` пустой ячейкой.
Для `Decimal("Infinity")` и `10**25 + 1` возникают TypeError и OverflowError
без контекста. Нужно проверить значения до конвертации в Arrow и сохранить
пропуски. Для неподдерживаемой схемы Arrow в ошибке тоже нужен адрес.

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

### Контекст ошибок write_dataframe

На установленной сборке до исправления `arrow_number` и `arrow_decimal`
передавали в проверку только имя операции. Теперь сохраняется полный
контекст `write_dataframe: Report!B2`. До исправления шесть тестов для
float и int и четыре для Decimal128 и Decimal256 воспроизвели потерю
контекста. После пересборки все десять прошли. Проверены отказы после
первого допустимого значения, сохранность данных и стиля в новой и открытой
Workbook, `commit()`, повторное чтение и ZIP/XML.

После `bash target/ruxcel-rebuild.sh` прошли 49 тестов.

```bash
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'dataframe_numeric_error or dataframe_values_that_lose_excel_precision or worksheet_writes_arrow_pandas_and_polars_dataframes or arrow_record_batch_maps or matrix_and_dataframe_snapshot or unsupported_arrow_schema or nonfinite_numbers or numeric_alias or numeric_scalars'
```

Отдельно на обеих книгах сверены 12 числовых типов Arrow, включая
15 значащих цифр, и отказы для UInt64, Float32, Dictionary, pandas
и Polars. Прошли Ruff, `cargo fmt -- --check`,
`cargo clippy --locked --offline --lib -- -D warnings` и строгий mypy
для `workbook.py`, `ruxcel.pyi` и `tests/e2e/typecheck/valid.py`.

### После ревью 9fd4801

При конвертации pandas в Arrow терялось различие между NaN и пропуском.
Теперь до конвертации проверяются NaN в столбцах с NumPy float dtype и
числовые scalar в object, включая значения категорий. Для недопустимых
Decimal и целых, в том числе `numpy.uint64(2**64 - 1)`, проверка срабатывает
до ошибки конвертации. Отказ содержит `write_dataframe: Report!B2`.
Контекст также передаётся при отказе для неподдерживаемых схем Arrow,
включая Decimal64. Набор поддерживаемых схем сохранён.

Граница проверки проходит по данным, полученным от pandas. Для `[1, None]`
pandas может заранее заменить None на NaN в float64. Такой NaN уже
неотличим от введённого числа и вызывает ValueError. Если в object
сохранились None, pandas.NA или pandas.NaT, они записываются как Blank.
Пропуски в nullable, категориальных и строковых столбцах также сохраняются.

Отдельно воспроизведено переполнение при передаче `10**25` из столбца
object в Arrow. В числе одна значащая цифра, и `write` сохраняет его.
Для обоих путей `from_pandas` и `from_arrays` исходный OverflowError
теперь доступен через `ValueError.__cause__`. Сообщение указывает адрес
и ограничение диапазона при конвертации в Arrow. Оба теста проверяют
сохранность ранее записанного числа после отказа и повторного чтения.

На пересобранном wheel CPython 3.14 с pandas 3.1.2 и pyarrow 26.0.1
прошли 244 теста. Проверены уникальные и повторные имена столбцов, новая и
открытая Workbook, неизменность ячеек после отказа, даты, стили, `commit()`,
чтение из bytes и ZIP/XML. Прошли Ruff, rustfmt, Clippy и строгий mypy для
`workbook.py`, `ruxcel.pyi` и `tests/e2e/typecheck/valid.py`.

```bash
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'pandas or dataframe or arrow or nonfinite_numbers or numeric_alias or numeric_scalars'
```
