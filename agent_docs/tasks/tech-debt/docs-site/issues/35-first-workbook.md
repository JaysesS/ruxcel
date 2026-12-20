# 35. Пройти от Home до первого XLSX

Type: task
Status: resolved
Blocked by: 07, 34

## What to build

Читатель переходит с главной в Getting Started, устанавливает Ruxcel,
создаёт [отчёт о багах](../spec.md#example) и открывает полное руководство.

## Acceptance criteria

- [x] В MkDocs воспроизведены оформление Home, знак, локальные шрифты с лицензиями, иллюстрация и действия Get started, Benchmarks и Open guide. Карточки Data integrations и API Reference ведут к доступным материалам по мере их появления. Основные ссылки доступны без JavaScript.
- [x] На Home, в Getting Started и Create одинаковый проверяемый исходник. Код рядом с листом, типы, имена книги и Worksheet совпадают. На телефоне блоки расположены друг под другом.
- [x] В чистом окружении с целевым пакетом из пустого каталога получается bugs.xlsx. Проверка книги подтверждает 24 в B2 и CSS gremlin в A3. До выхода на PyPI локальная проверка явно отделена от проверки публичной установки.
- [x] В браузере проверены переходы к Create и Benchmarks, копирование и ручное выделение при отказе. Нет ссылок на удалённые разделы.

## Comments

## Answer

Проверены установка из исходников, переходы, одинаковый Create и карточки начала работы.

Проверки на CPython 3.14 через scripts/run_docs_examples.py, mkdocs build --strict, scripts/check_docs_site.py и scripts/check_docs_browser.cjs (Chrome 320 и 1440 px). Исполненный текст сверен с HTML. См. также [журнал](../../../preflight-log.md).
