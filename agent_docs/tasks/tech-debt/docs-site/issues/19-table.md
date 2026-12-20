# 19. Создать Excel Table

Type: task
Status: resolved
Blocked by: 07

## What to build

Создать таблицу BugStats средствами Ruxcel.

## Acceptance criteria

- [x] В [Guides → More examples](../spec.md#recipes) доступны исполнимый скрипт Ruxcel, копирование и ссылка на API.
- [x] Показана передача данных и заголовков через TableSpec.
- [x] В BugStats на A1:C4 сохранены заголовки, автофильтр и строки данных без дублирования первой строки.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

18 декабря 2026 года. По [уточнению владельца](../questions.md#revision)
пример Ruxcel перенесён в Guides → More examples.

## Answer

По XML проверены единственная BugStats A1:C4, три заголовка и autoFilter A1:C4.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
