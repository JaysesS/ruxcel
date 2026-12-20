# 22. Показать экспорт pandas DataFrame

Type: task
Status: resolved
Blocked by: 07

## What to build

Записать pandas DataFrame на лист Bugs через Worksheet.write_dataframe.

## Acceptance criteria

- [x] В Guides есть [пример экспорта](../spec.md#tabular-inputs) с установкой зависимостей. Проверяется тот же скрипт Ruxcel, который читатель копирует.
- [x] Пример указывает extra pandas и содержит именованный индекс и nullable-колонку. Показано, как исключить индекс и почему MultiIndex требует подготовки.
- [x] В сохранённой книге один ряд заголовков, нет колонки индекса. В строке CSS gremlin значение Coffees отсутствует, C3 пуста, остальные числа и строки сохранили типы.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

## Answer

pandas с именованным индексом и Int64. В XML три колонки и пропуск C3.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
