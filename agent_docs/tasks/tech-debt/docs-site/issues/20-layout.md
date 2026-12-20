# 20. Настроить разметку листа

Type: task
Status: resolved
Blocked by: 07

## What to build

Задать ширину колонки, закрепить строки и объединить ячейки.

## Acceptance criteria

- [x] В [Guides → More examples](../spec.md#recipes) доступны исполнимый скрипт Ruxcel, копирование и ссылка на API.
- [x] Объединён заголовок Bugs and coffee в A1:C1, данные записаны в A2:C5, задана ширина A, закреплены две строки.
- [x] Проверены объединение, ширина, данные и граница закрепления после сохранения.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

18 декабря 2026 года. По [уточнению владельца](../questions.md#revision)
пример Ruxcel перенесён в Guides → More examples.

## Answer

Проверены A1:C1, данные A2:C5, ширина A и frozen pane A3.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
