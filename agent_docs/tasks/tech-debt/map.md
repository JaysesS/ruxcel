# Технический долг Ruxcel — карта задач

Нормативный контекст: [spec](spec.md), [глоссарий](../../CONTEXT.md),
[сводка первого релиза](../release-readiness.md). Сверка 2026-12-20.

Статус и Blocked by в issue — источник истины. needs-info означает
зависимость от записанного ответа; ready-for-agent допускает технические
зависимости, поэтому перед работой нужно проверить их завершение.

## Архитектура

- [31. Отрефакторить архитектуру Ruxcel](issues/31-architecture-refactoring.md) — needs-triage. [Оценка после O20](issues/31-architecture-refactoring.md#оценка-2026-12-20--5486a88), реализация после выпуска.

## Документация и локальные проверки

[Актуальная приёмка](../preflight-0.0.1.md) · [Сайт и задачи D](docs-site/map.md) · [README](../readme/map.md)

- [33. Ручная сборка релизного комплекта в GitHub Actions](issues/33-release-workflow.md) — resolved. [Workflow и локальные проверки](issues/33-release-workflow.md#answer).

- [32. Интеграция проверок и отчёт](issues/32-release-verification.md) — resolved. [Проверка](issues/32-release-verification.md#answer).

- [30. Усилить проверки Rust и Python](issues/30-strict-lint.md) — resolved. [Результаты проверок](issues/30-strict-lint.md#answer).

- [29. Исключить локальные файлы из будущего коммита](issues/29-local-git-files.md) — resolved. [Проверены исключения и прототип](issues/29-local-git-files.md#answer).

- [10: Написать пользовательскую документацию и исполнимые примеры](issues/10-write-user-docs-and-examples.md) — resolved. Подготовлены английские руководства и Concepts, пять примеров выполняются при сборке, проверены ссылки на API (`0f7a5c7`).
- [25. Восстановить локальные статические проверки проекта](issues/25-local-static-checks.md) — resolved. Подтверждены dev-установка, make lint, проверки примеров и отдельных Rust crates (`110d26a`).
- [26. Исправить типизацию проверок установленной книги](issues/26-installed-test-types.md) — resolved. Прямой mypy без ошибок, проверены 1948 сценариев и 253 блока pytest.raises (`2401198`).
- [27. Исключить target из фонового анализа Pylance](issues/27-pylance-exclude-target.md) — resolved. Настройки проекта исключают каталог сборки.
- [28. Подготовить промпт для исследования отставания Ruxcel](issues/28-performance-research-prompt.md) — resolved. [Задание и проверка данных](issues/28-performance-research-prompt.md#answer).

## Независимость Workbook IR

- [07: Согласовать и обеспечить независимость Workbook IR](issues/07-workbook-domain-boundary.md) — resolved; завершена инкрементами 14–19.
  - [14: Выделить независимую Workbook IR-модель](issues/14-independent-workbook-domain.md) — resolved; чистая IR и OOXML provenance разделены.
  - [15: Перенести правила Workbook в domain](issues/15-domain-workbook-rules.md) — resolved; domain-операции, формулы и materialization отделены от PyO3/I/O.
  - [16: Ввести application-сценарии Workbook и порты](issues/16-application-workbook-service.md) — resolved; application service и порты проверены fake-адаптерами.
  - [17: Перенести XLSX и filesystem в adapters](issues/17-ooxml-and-filesystem-adapters.md) — resolved; OOXML reader/writer/patcher и atomic filesystem storage изолированы в adapters.
  - [18: Переключить PyO3 API на application-сценарии](issues/18-migrate-python-workbook-adapter.md) — resolved; Template scenario перенесён в application.
  - [19: Завершить переключение на независимый Workbook IR](issues/19-cut-over-independent-workbook-ir.md) — resolved; legacy transition удалён и проверки пройдены.

## Выполнено в указанном scope

- [23. Проверить спецификации и задачи плана измерений](issues/23-check-specs-and-tickets.md) — resolved. [Разбивка и зависимости](../benchmarks/grilling.md#разбивка-на-задачи).
- [22. Сверить код и спланировать приёмку и парные бенчмарки](issues/22-plan-library-and-benchmarks.md) — resolved. [Результат аудита](../release-readiness.md) и [вопросы](../benchmarks/grilling.md).
- [09: Собрать каркас генерируемой API-документации](issues/09-build-generated-api-docs.md) — resolved; строгая статическая сборка API Reference без импорта extension.
- [01: Docstrings для публичных методов stub API](issues/01-public-stub-docstrings.md) — resolved; весь публичный stub документирован без изменения сигнатур.
- [04: Добавить MIT-лицензию](issues/04-add-mit-license.md) — resolved; LICENSE и metadata wheel/sdist проверены.
- [12: Make lint не проходит](issues/12-fix-make-lint.md) — resolved.
- [13: Синхронизировать документацию после исправлений bug-fixes](issues/13-sync-bug-fix-documentation.md) — resolved.
- [02: README для пользователей и разработчиков](issues/02-readme-for-users-and-contributors.md) — resolved.
- [03: Согласовать трекер Excel Engine](issues/03-reconcile-excel-engine-tracker.md) — resolved.
- [05: Актуализировать трекеры фич](issues/05-audit-feature-trackers.md) — resolved.
- [06: Сверить задачи с кодом и готовностью первого релиза](issues/06-review-first-release-readiness.md) — resolved.
- [08: Спроектировать генерируемую пользовательскую документацию](issues/08-design-generated-api-docs.md) — resolved; результат: 09 и 10.
- [11: Синхронизировать план пользовательской документации](issues/11-sync-generated-docs-plan.md) — resolved.

Аудиты 03, 05 и 06 сохранены как история; новые находки перечислены ниже.

## Новые задачи ревью 2026-10-10

- [20: Общий test gate не запускает Rust unit-тесты внутренних crates](issues/20-run-all-rust-tests-in-common-gate.md) — resolved; make test запускает все четыре Rust crates и Python e2e.
- [21: Вынести сортировку Excel Table из Python-адаптера](issues/21-move-excel-table-sort-out-of-python-adapter.md) — resolved; сортировка вынесена из Python-адаптера.

## Сайт документации

- [24. Исследовать дизайн сайта](issues/24-docs-site-design.md) — resolved. [Отдельный трекер](docs-site/map.md).
