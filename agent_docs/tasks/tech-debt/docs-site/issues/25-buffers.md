# 25. Показать запись NumPy и memoryview

Type: task
Status: resolved
Blocked by: 07

## What to build

Записать числа из NumPy ndarray и memoryview через Worksheet.write_matrix.

## Acceptance criteria

- [x] В Guides есть [пример экспорта](../spec.md#tabular-inputs) с установкой зависимостей. Проверяется тот же скрипт Ruxcel, который читатель копирует.
- [x] Отдельно указаны зависимость NumPy для ndarray и пример memoryview из стандартной библиотеки. Описаны двумерность, поддерживаемый dtype, C-contiguous и native-endian.
- [x] В B2:C4 совпадают шесть чисел из Reports и Coffees без дополнительной строки заголовков. Объяснено ограничение для непрерывности буфера на примере среза.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

## Answer

NumPy int32 и двумерный memoryview дают ровно шесть чисел B2:C4.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
