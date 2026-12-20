# 13. Создать Workbook и Worksheet

Type: task
Status: resolved
Blocked by: 07

## What to build

Создать и сохранить книгу с одним пустым листом Bugs.

## Acceptance criteria

- [x] В [Guides → More examples](../spec.md#recipes) доступны исполнимый скрипт Ruxcel, копирование и ссылка на API.
- [x] Показано, где создаётся Worksheet и задаётся путь к XLSX.
- [x] В сохранённой книге ровно один пустой лист Bugs.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

18 декабря 2026 года. По [уточнению владельца](../questions.md#revision)
пример Ruxcel перенесён в Guides → More examples.

## Answer

В XML один лист Bugs без значений.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
