# 21. Получить XLSX в памяти

Type: task
Status: resolved
Blocked by: 07

## What to build

Получить XLSX bytes без задания выходного пути.

## Acceptance criteria

- [x] В [Guides → More examples](../spec.md#recipes) доступны исполнимый скрипт Ruxcel, копирование и ссылка на API.
- [x] Виден путь от создания Workbook до получения bytes.
- [x] Результат открывается из памяти. Проверены лист Bugs, значения и типы A1:C4.
- [x] По [правилам проверки](../spec.md#checks) на целевом wheel выполнен скрипт из собранной страницы. Проверены результат, копирование и переход к актуальному API.

## Comments

18 декабря 2026 года. По [уточнению владельца](../questions.md#revision)
пример Ruxcel перенесён в Guides → More examples.

## Answer

Проверены bytes без файла и все значения при повторном открытии.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
