# 23. Показать экспорт Apache Arrow

Type: task
Status: resolved
Blocked by: 07

## What to build

Передать одинаковые колонки в Worksheet.write_dataframe как PyArrow Table и RecordBatch.

## Acceptance criteria

- [x] В Guides есть [пример экспорта](../spec.md#tabular-inputs) с установкой зависимостей. Проверяется тот же скрипт Ruxcel, который читатель копирует.
- [x] Указан extra arrow. Объяснены различие между Arrow Table и Excel Table, обработка null и ограничение вложенных типов.
- [x] Оба входа дают одинаковые заголовки, порядок строк и значения в Bugs, включая пустую C3.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

## Answer

Table и RecordBatch дают одинаковые адреса, типы и пустую C3.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
