# Технический долг Ruxcel — карта задач

Нормативный контекст: [spec](spec.md), [глоссарий](../../CONTEXT.md),
[сводка первого релиза](../release-readiness.md). Аудит: 2026-09-11.

Статус и Blocked by в issue — источник истины. needs-info означает
зависимость от записанного ответа; ready-for-agent допускает технические
зависимости, поэтому перед работой нужно проверить их завершение.

## Ожидают ответов

- [04: Добавить MIT-лицензию](issues/04-add-mit-license.md) — needs-info.
- [07: Согласовать и обеспечить независимость Workbook IR](issues/07-workbook-domain-boundary.md) — needs-info.

## Определены для агента

- [01: Docstrings для публичных методов stub API](issues/01-public-stub-docstrings.md) — ready-for-agent.
- [09: Собрать каркас генерируемой API-документации](issues/09-build-generated-api-docs.md) — ready-for-agent; blocked by 01.
- [10: Написать пользовательскую документацию и исполнимые примеры](issues/10-write-user-docs-and-examples.md) — ready-for-agent; blocked by 09.

## Выполнено в указанном scope

- [12: Make lint не проходит](issues/12-fix-make-lint.md) — resolved.
- [13: Синхронизировать документацию после исправлений bug-fixes](issues/13-sync-bug-fix-documentation.md) — resolved.
- [02: README для пользователей и разработчиков](issues/02-readme-for-users-and-contributors.md) — resolved.
- [03: Согласовать трекер Excel Engine](issues/03-reconcile-excel-engine-tracker.md) — resolved.
- [05: Актуализировать трекеры фич](issues/05-audit-feature-trackers.md) — resolved.
- [06: Сверить задачи с кодом и готовностью первого релиза](issues/06-review-first-release-readiness.md) — resolved.
- [08: Спроектировать генерируемую пользовательскую документацию](issues/08-design-generated-api-docs.md) — resolved; результат: 09 и 10.
- [11: Синхронизировать план пользовательской документации](issues/11-sync-generated-docs-plan.md) — resolved.

Аудиты 03 и 05 сохранены как история; актуальное состояние отражает аудит 06.
