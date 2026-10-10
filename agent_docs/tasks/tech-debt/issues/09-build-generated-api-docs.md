# 09: Собрать каркас генерируемой API-документации

Type: task
Status: resolved
Blocked by: none

## Goal

Добавить локальную строгую сборку статического сайта Ruxcel с автоматически
сгенерированным из `ruxcel.pyi` API Reference.

## Prerequisite

- [tech-debt/01: Docstrings для публичных методов stub API](01-public-stub-docstrings.md) — resolved.

## Agreed

- Toolchain: MkDocs, Material for MkDocs и mkdocstrings-python.
- API Reference использует `ruxcel.pyi` как источник signatures и docstrings.
- Docstrings разбираются в Google style.
- Сайт и интерфейс документации — только на English.
- Branding: название Ruxcel, встроенная spreadsheet-иконка Material и зелёный
  accent; собственные templates, CSS и логотип не нужны.
- Одна API Reference page документирует весь публичный модуль `ruxcel`.
- `make docs` создаёт автономный статический каталог `site/` и завершается ошибкой
  при warning.
- Для preview достаточно штатной команды `uv run mkdocs serve`.
- Deploy, version switcher и hosting configuration не входят в scope.

## Scope

- Добавить docs dependencies в проект и конфигурацию MkDocs.
- Добавить минимальные Home и API Reference pages, достаточные для сборки.
- Включить поиск, навигацию и копирование code blocks средствами Material.
- Добавить проверку наличия docstrings у публичных классов, enum, enum members,
  callable и properties из scope задачи 01; `__version__` исключить.
- Добавить `make docs` для запуска проверки и строгой сборки сайта.

## Exit criteria

- На чистом checkout после установки docs dependencies команда `make docs`
  завершается без warnings и создаёт `site/`.
- Сайт открывается без server-side runtime; поиск и навигация используют файлы
  внутри артефакта.
- API Reference показывает публичные сущности, signatures, аргументы, описания,
  return values и declared exceptions из `ruxcel.pyi`.
- Удаление обязательного public docstring делает `make docs` неуспешной.
- Сборка не требует импорта собранного Rust/PyO3 extension.

## Answer

Добавлен локальный MkDocs/Material сайт с одной API Reference page, поиском, навигацией и копированием code blocks. mkdocstrings-python строит сигнатуры и Google-style описания из `ruxcel.pyi`; временный stub-package создаётся при сборке без импорта Rust extension. `make docs` сначала проверяет docstrings публичных классов, enum members, callable и properties, затем выполняет `mkdocs build --strict`. Перегрузки методов отображаются с исходными сигнатурами. Сборка в отдельном окружении без установленного `ruxcel` прошла; HTML, CSS, JS и поисковый индекс находятся в `site/`.
