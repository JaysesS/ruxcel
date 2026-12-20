# 37. Прочитать число и текст из отчёта Bugs

Type: task
Status: resolved
Blocked by: 07

## What to build

Из Create читатель переходит в Read, узнаёт, какой XLSX нужен,
и читает две ячейки через ReadWorkbook.

## Acceptance criteria

- [x] На странице есть условие запуска, ссылка на Create, код, ожидаемый вывод и ссылки на API для открытия книги и чтения свойств Cell.
- [x] В изолированном каталоге сначала выполнен Create, затем тот же Read, который копируется со страницы. Вывод содержит 24.0 из B2 и CSS gremlin из A3. Входной файл не меняется.
- [x] Проверены адреса, типы и вывод, переходы Create → Read → Edit и работа копирования на странице.

## Comments

## Answer

После Create проверены stdout 24.0 и CSS gremlin, исходная книга неизменна.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
