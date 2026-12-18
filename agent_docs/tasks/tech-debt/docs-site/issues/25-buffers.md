# 25. Показать запись NumPy и memoryview

Type: task
Status: ready-for-agent
Blocked by: 07

## What to build

Записать числа из NumPy ndarray и memoryview через Worksheet.write_matrix.

## Acceptance criteria

- [ ] В Guides есть [пример экспорта](../spec.md#tabular-inputs) с установкой зависимостей. Проверяется тот же скрипт Ruxcel, который читатель копирует.
- [ ] Отдельно указаны зависимость NumPy для ndarray и пример memoryview из стандартной библиотеки. Описаны двумерность, поддерживаемый dtype, C-contiguous и native-endian.
- [ ] В B2:C4 совпадают шесть чисел из Reports и Coffees без дополнительной строки заголовков. Объяснено ограничение для непрерывности буфера на примере среза.
- [ ] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments
