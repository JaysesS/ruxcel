# 05. Выбрать сценарий и экспортировать таблицу

Type: task
Status: resolved
Blocked by: none

## What to build

Из Guides читатель находит нужную операцию, выбирает интеграцию и сверяет Python-вызов с доступным справочником.

## Acceptance criteria

- [x] В порядке [варианта A](../variants/A.md) видны три сценария Guides, таблица Data integrations и API Reference. ReadWorkbook, Best-effort edit и Template описаны согласно публичному контракту.
- [x] Для редактирования указаны сохранение копии и предупреждения об ограничениях. Проверены переходы к поставляемым сигнатурам и рабочим примерам.
- [x] Для pandas, Arrow и Polars отдельно проверены команды установки из локальной копии с нужным extra. Через Worksheet.write_dataframe записаны и повторно прочитаны малые таблицы для pandas DataFrame, Arrow Table, RecordBatch и Polars DataFrame.
- [x] До запуска сайта Hosted docs pending остаётся текстом. В README нет сравнений производительности и ссылок на внутреннюю галерею.

## Comments

Часть [задачи 01](01-redesign-readme.md). [Эталон A](../variants/index.html#A) · [Условия проверки](../spec.md#testing-decisions).

## Answer

В трёх новых окружениях CPython 3.14 установлены отдельно
`python -m pip install ".[arrow]"`, `".[polars]"` и `".[pandas]"`.
Скрипты arrow, batch, polars и pandas прошли проверку заголовков, строк,
типов и C3 через scripts/run_docs_examples.py. Пути из README проверены
на диске, для API сохранены сигнатуры и примеры. Публичные URL ждут 07.
