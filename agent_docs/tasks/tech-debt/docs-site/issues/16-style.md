# 16. Оформить заголовок и числа

Type: task
Status: resolved
Blocked by: 07

## What to build

Оформить отчёт с помощью Style.

## Acceptance criteria

- [x] В [Guides → More examples](../spec.md#recipes) доступны исполнимый скрипт Ruxcel, копирование и ссылка на API.
- [x] Заголовок A1:C1 полужирный, значения Coffees в C2:C4 имеют числовой формат с двумя знаками после запятой.
- [x] При повторном чтении проверены шрифт, числовой формат и типы значений.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

18 декабря 2026 года. По [уточнению владельца](../questions.md#revision)
пример Ruxcel перенесён в Guides → More examples.

## Answer

Проверены bold у A1:C1, формат 0.00 у C2:C4 и числовые значения.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
