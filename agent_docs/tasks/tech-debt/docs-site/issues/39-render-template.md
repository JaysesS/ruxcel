# 39. Получить новый отчёт из Template

Type: task
Status: resolved
Blocked by: 07

## What to build

Читатель создаёт шаблон, компилирует его и получает отдельную книгу
из данных о баге без предварительно подготовленных файлов.

## Acceptance criteria

- [x] В Templates есть исходный Workbook, заполнители Bug и Reports, Template.compile, контекст, Template.render, сохранение и переходы к API.
- [x] Код из браузера выполняется из пустого каталога. В report.xlsx на листе Bugs проверены заголовки, текст Off by one в A2 и число 24 в B2. Выражения шаблона не попали в результат.
- [x] Повторный render с другим контекстом даёт независимую книгу. Значения первого результата остаются исходными. Предпросмотр и скопированный код сверены с первым запуском.

## Comments

## Answer

Проверены report.xlsx, подстановки, независимость второго результата и неизменность заполнителей исходника.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
