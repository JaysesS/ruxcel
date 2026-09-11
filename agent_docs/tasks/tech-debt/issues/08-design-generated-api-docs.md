# 08: Спроектировать генерируемую пользовательскую документацию

Type: grilling
Status: resolved

## Goal

Согласовать назначение, состав, источник истины, формат артефакта и публикацию
современной пользовательской документации Ruxcel, затем выделить минимальные
задачи для её создания.

## Known facts

- Публичный Python API описан в `ruxcel.pyi`.
- Docstrings для него уже выделены в задачу [01](01-public-stub-docstrings.md).
- Результат должен быть статическим артефактом, пригодным для публикации на сайте.
- Runtime реализован на Rust/PyO3, а отдельного docs toolchain и CI deploy сейчас нет.
- `ruxcel.pyi` расходится с runtime; исправление уже выделено в
  [bug-fixes/19](../../bug-fixes/issues/19-complete-installed-type-contract.md).
- API ещё меняется и пакет пока не опубликован в PyPI.

## Open questions

- Нет.

## Agreed

- Основной читатель — пользователь Python API.
- Первый путь: установить Ruxcel, создать Workbook, записать данные и сохранить XLSX.
- Интерактивность первой версии: навигация, поиск, раскрываемые разделы и
  копирование примеров; выполнение кода и XLSX-песочница не входят в scope.
- Пользовательская документация и docstrings пишутся только на English.
- API Reference генерируется из `ruxcel.pyi`; отдельной копии API-описаний нет.
- До генерации должны быть закрыты расхождения stub/runtime из `bug-fixes/19`.
- Первая версия содержит Getting Started, guides для create/read/edit, concepts и
  полный API Reference; roadmap и ещё не реализованный API исключены.
- До появления двух поддерживаемых релизов сайт показывает только текущую версию.
- Сборка локально создаёт автономный каталог статических HTML/CSS/JS; deploy и
  выбор hosting не входят в первую версию.
- Toolchain: MkDocs, Material for MkDocs и mkdocstrings-python.
- Docstrings используют Google style и не повторяют типы из signatures.
- Основные примеры хранятся как исполнимые `.py`-файлы, проверяются автоматически
  и встраиваются в страницы без копирования кода.
- В первой версии используется стандартная Material theme с названием, логотипом
  и цветами; собственные templates и CSS не добавляются.
- Навигация v1: Home, Getting Started, Guides (Create, Read, Edit, Templates),
  Concepts и API Reference.
- API Reference остаётся одной генерируемой страницей, пока размер не создаёт
  доказанной проблемы навигации или скорости.
- Docs build проходит строго без warnings, выполняет основные примеры и проверяет
  docstrings всех публичных классов, enum, callable и properties, кроме `__version__`.
- Branding v1: название Ruxcel, встроенная spreadsheet-иконка Material и зелёный
  accent; отдельный логотип не создаётся.
- Getting Started показывает будущую пользовательскую команду `pip install ruxcel`;
  публичная публикация сайта ожидает первого релиза пакета.
- `make docs` строго собирает каталог `site/`; для preview используется напрямую
  `uv run mkdocs serve` без дополнительного wrapper-а.
- План использует существующие `bug-fixes/19` и `tech-debt/01`, затем две новые
  задачи: docs toolchain/API Reference и narrative docs/исполняемые примеры.

## Comments

- 2026-09-11: начата design-сессия `grill-with-docs`.

## Answer

Согласован English-only статический сайт на MkDocs, Material for MkDocs и
mkdocstrings-python. API Reference генерируется из синхронизированного
`ruxcel.pyi`; narrative docs состоят из Home, Getting Started, Concepts и Guides
для Create, Read, Edit и Templates. Сборка и исполнимые примеры проверяются через
`make docs`. Реализация разделена на [09](09-build-generated-api-docs.md) и
[10](10-write-user-docs-and-examples.md) с явными блокерами.
