# 14. Записать отдельные ячейки

Type: task
Status: resolved
Blocked by: 07

## What to build

Записать число и текст по адресу без промежуточной матрицы.

## Acceptance criteria

- [x] В [Guides → More examples](../spec.md#recipes) доступны исполнимый скрипт Ruxcel, копирование и ссылка на API.
- [x] Для каждого адреса показан аргумент, задающий тип значения.
- [x] После открытия B2 содержит 24, A3 содержит CSS gremlin. Остальные ячейки пусты.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

18 декабря 2026 года. По [уточнению владельца](../questions.md#revision)
пример Ruxcel перенесён в Guides → More examples.

## Answer

B2 — число 24, A3 — CSS gremlin. Остальных значений в XML нет.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
