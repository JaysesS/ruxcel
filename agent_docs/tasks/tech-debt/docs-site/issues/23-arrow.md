# 23. Показать экспорт Apache Arrow

Type: task
Status: ready-for-agent
Blocked by: 07

## What to build

Передать одинаковые колонки в Worksheet.write_dataframe как PyArrow Table и RecordBatch.

## Acceptance criteria

- [ ] В Guides есть [пример экспорта](../spec.md#tabular-inputs) с установкой зависимостей. Проверяется тот же скрипт Ruxcel, который читатель копирует.
- [ ] Указан extra arrow. Объяснены различие между Arrow Table и Excel Table, обработка null и ограничение вложенных типов.
- [ ] Оба входа дают одинаковые заголовки, порядок строк и значения в Bugs, включая пустую C3.
- [ ] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments
