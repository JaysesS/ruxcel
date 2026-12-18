# 101. Принимать заявленные числовые форматы native memoryview

Type: task
Status: resolved
Blocked by: 69

## What to build

Поддержать допустимые представления native-endian примитивов в memoryview согласно контракту write_matrix, без дополнительной зависимости. Прежние ограничения на расположение и тип данных остаются.

## Проблема и воспроизведение

На `be98c36` через установленный Python API. На Linux x86_64 `write_matrix('A1', memoryview(((ctypes.c_int*2)*2)((1,2),(3,4))))` вызывает NotImplementedError. То же с c_double. `memoryview(bytearray(32)).cast('n', shape=(2,2))` и вариант с N дают ValueError. Это двумерные C-contiguous native-endian буферы целых или float64.

## Ожидаемое поведение и Acceptance criteria

- [x] Проверить ctypes, явный native-порядок, целые n и N, числа и bool, прежние NumPy и memoryview через установленный API. Проверить snapshot после изменения исходного буфера, XML и повторное чтение.
- [x] Сохранить отказы для недопустимых типов, байтового порядка, формы и непрерывности. Исключить частичную запись и утечку NotImplementedError. Сохранить публичные сигнатуры.

## Контекст

[Контракт Excel Engine](../../excel-engine/spec.md#implementation-decisions) и [автоматическая приёмка](../../excel-engine/issues/50-code-acceptance.md). Подтверждённое нарушение блокирует выпуск.

## Comments

## Answer

На установленной сборке `e6c0fe5` проверка формата пропускала явный native-порядок,
но `memoryview.tolist()` завершался `NotImplementedError` для ctypes.
Коды `n` и `N` отклонял валидатор. В PyO3-адаптере `src/lib.rs` явный
порядок теперь обрабатывает стандартный `struct.Struct.iter_unpack` по строкам
с проверкой размера. Форматы `n` и `N` допустимы без префикса или с `@`.
Для пустых матриц сохранена проверка границ по числу строк. Публичный API и зависимости прежние.

В `tests/e2e/installed/workbook.py` добавлены 23 случая для snapshot, чтения
до и после commit, ZIP/XML и повторного открытия новой и изменённой книги,
пустых измерений и атомарных отказов. До исправлений воспроизведены 10 отказов
ctypes и 4 отказа для `n` и `N`. Отдельно проверена нулевая ширина,
при которой `iter_unpack` выдавал `struct.error`.

После пересборки и установки wheel на CPython 3.14 Linux x86_64 прошли 65 проверок.

```sh
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'memoryview or numpy_matrix or numpy_buffers or one-dimensional-buffer or nonfinite_numbers_or_excess_precision or empty_batch_preserves_table'
```

Прошли `cargo fmt -- --check`, `cargo clippy --locked --offline --lib -- -D warnings`,
`ruff-check` и точечный mypy новых тестов с их вспомогательными функциями.
Дополнительно проверены read-only `n`, `N`, `@n`, `@N`, `@i` и совпадение
поведения пустых ctypes и NumPy на последней строке листа.

После ревью на `83760c1` два дополнительных теста показали, что при выходе
за правую или нижнюю границу листа библиотека успевала разобрать `NaN`
вместо отказа по границам. Теперь `buffer_matrix` проверяет диапазон
по начальной ячейке и форме буфера до `tolist()`, `iter_unpack()`
и выделения пустых строк. Форма `(0, 2)` в `XFD1` остаётся пустой операцией,
а `(2, 0)` на последней строке вызывает `ValueError`.

После пересборки та же выборка прошла полностью, 67 тестов. Проверены
сохранность исходной ячейки при отказе, XML и повторное чтение. Отдельно
проверена запись вплоть до `XFD1` и `A1048576`. Повторно прошли Rust fmt,
Clippy для библиотеки, `ruff-check` и точечный mypy тестов B101.
