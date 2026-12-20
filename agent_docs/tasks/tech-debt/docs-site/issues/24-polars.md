# 24. Показать экспорт Polars DataFrame

Type: task
Status: resolved
Blocked by: 07

## What to build

Передать Polars DataFrame через Arrow и записать на лист Bugs.

## Acceptance criteria

- [x] В Guides есть [пример экспорта](../spec.md#tabular-inputs) с установкой зависимостей. Проверяется тот же скрипт Ruxcel, который читатель копирует.
- [x] Указан extra polars. В каждом примере видны подготовка одного DataFrame, запись заголовков и сохранение.
- [x] После открытия сохранены порядок колонок, числовые и текстовые типы, позиции строк и пустая C3.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

## Answer

Polars сохраняет порядок и числовые типы, C3 пустая.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
