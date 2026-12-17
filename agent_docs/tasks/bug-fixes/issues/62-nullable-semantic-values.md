# 62. Записывать пропущенные скалярные значения как Blank

Type: task
Status: resolved
Blocked by: 40

## What to build

Соблюдать [правило scalar](../../excel-engine/spec.md#implementation-decisions) для `None`, pandas `NA` и `NaT`. Пропущенное значение записывает Blank с сохранением прямого Style. Формат semantic alias не назначается пропущенному значению. Сохранить требование `blank=True`, ровно одного известного alias и проверки обычных значений.

## Проблема и воспроизведение

На `ef255c0` через установленный Python API. На ячейке с прямым оформлением передать `money=None` или `percent=None`. `Worksheet.write` возвращает TypeError. При передаче pandas `NA` и `NaT` в `text`, `number`, `boolean`, `date`, `datetime`, `time`, `money`, `percent`, `formula`, `link` либо `error` получаются TypeError или ValueError. Это расходится с правилом для пропущенных scalar, проверенным при ревью [40](40-full-style-serialization.md).

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить для Worksheet.write все aliases с пропущенными значениями, новую и открытую Workbook, commit и повторное открытие, исходные значения, форматы и ссылки. Сравнить соседний batch-путь записи тех же scalar. Не смешивать с пустым текстом из [42](42-empty-text-round-trip.md).
- [x] Не принимать неизвестный alias, `blank=None` или `blank=False`, сохранить отказы для NaN и бесконечности как чисел. Не приравнивать к NA обычные строки и объекты по их текстовому представлению.
- [x] Согласовать stubs и описания, не ослабляя проверку остальных входов. Учесть необязательность pandas. Не вводить новых аргументов или обязательных зависимостей.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `cfa4d8a` все шесть сочетаний новой и открытой книги с
`None`, `pandas.NA` и `pandas.NaT` дали TypeError. Проверка пропусков отсутствовала
у `money` и `percent`, остальные aliases и batch распознавали только `None`.
В PyO3 все 11 aliases и batch теперь сравнивают пропуски по идентичности.
Проверка использует уже загруженный pandas. Для `blank` допустим только Python
`True`, включая отказ для `numpy.bool_(True)`. При NaN и ±infinity batch больше
не скрывает ValueError за ошибкой неподдерживаемого типа.

Проверены прямой Style, явная замена оформления, удаление Formula и Link,
соседняя ссылка, значения до и после commit, повторное открытие и ZIP/XML.
После пересборки wheel на CPython 3.14 с pandas 3.1.2 прошли 39 проверок:

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'nullable_alias or missing_value or nonfinite_numbers or semantic_format or defaults_format or distinguishes_blank or styled_blanks_survive or writes_number or writes_formula or writes_dates or writes_boolean or writes_text or numpy_matrix or batch_writes or writes_arrow_pandas'
```

Прошли отдельный round-trip установленного расширения без pandas, `cargo fmt`,
`cargo clippy --locked --all-targets --offline -- -D warnings` и Ruff.
В `ruxcel.pyi` пропуски описаны узкими Protocol, чтобы отсутствие pandas-stubs
не подменяло типы scalar на Any. mypy и pyright приняли `valid.py` и отклонили
все 21 ошибочное выражение в `invalid.py`. Дополнительно mypy с
`--no-site-packages --ignore-missing-imports` отклонил все восемь некорректных
вызовов `write`.

После ревью `1432bbf` воспроизведены три падения проверки сообщения для NaN
и ±infinity. Числовая ошибка batch содержала только `write`. Теперь
`write_row`, `write_column`, `write_matrix` (включая buffer), `fill_range`
и `Range.fill` передают в проверку числа операцию, Worksheet и начальный адрес
или диапазон. Например, `write_row: Report!C8: number must be finite with at most 15 significant digits`.
Проверены ValueError, сохранность данных и Style после отказа и повторного
открытия. Отдельно проверен отказ для 16 значащих цифр. Прошли Ruff,
`cargo fmt -- --check`, Clippy и 49 проверок установленного wheel:

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'nonfinite_numbers or nullable_alias or missing_value or batch_writes or range_fill or numpy_matrix or numpy_buffers or dimensional_memoryview or writes_number or formula_cache or template_renders_scalar_placeholders'
```
