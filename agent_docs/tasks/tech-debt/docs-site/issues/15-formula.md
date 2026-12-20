# 15. Записать формулу

Type: task
Status: resolved
Blocked by: 07

## What to build

Записать сумму диапазона B2:B4 в B5.

## Acceptance criteria

- [x] В [Guides → More examples](../spec.md#recipes) доступны исполнимый скрипт Ruxcel, копирование и ссылка на API.
- [x] В B5 сохранено выражение суммы количества заявок из B2:B4. Проверяется само выражение, кеш учитывается отдельно.
- [x] Объяснено отличие кеша от выражения и отсутствие вычисления формулы библиотекой.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

18 декабря 2026 года. По [уточнению владельца](../questions.md#revision)
пример Ruxcel перенесён в Guides → More examples.

## Answer

B5 содержит SUM(B2:B4), cached_value отсутствует. Вычисление в Excel остаётся за E46.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
