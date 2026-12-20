# 05. Выбрать сценарий и экспортировать таблицу

Type: task
Status: ready-for-agent
Blocked by: none

## What to build

Из Guides читатель находит нужную операцию, выбирает интеграцию и сверяет Python-вызов с доступным справочником.

## Acceptance criteria

- [ ] В порядке [варианта A](../variants/A.md) видны три сценария Guides, таблица Data integrations и API Reference. ReadWorkbook, Best-effort edit и Template описаны согласно публичному контракту.
- [ ] Для редактирования указаны сохранение копии и предупреждения об ограничениях. Проверены переходы к поставляемым сигнатурам и рабочим примерам.
- [ ] Для pandas, Arrow и Polars отдельно проверены команды установки из локальной копии с нужным extra. Через Worksheet.write_dataframe записаны и повторно прочитаны малые таблицы для pandas DataFrame, Arrow Table, RecordBatch и Polars DataFrame.
- [ ] До запуска сайта Hosted docs pending остаётся текстом. В README нет сравнений производительности и ссылок на внутреннюю галерею.

## Comments

Часть [задачи 01](01-redesign-readme.md). [Эталон A](../variants/index.html#A) · [Условия проверки](../spec.md#testing-decisions).
