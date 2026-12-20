# Agent docs

Локальная документация для агентской разработки, отслеживаемая в Git.

Это внутренняя инженерная документация. Пользовательский English-only сайт
включает [API Reference](tasks/tech-debt/issues/09-build-generated-api-docs.md),
[руководства и примеры](tasks/tech-debt/issues/10-write-user-docs-and-examples.md).
Локальная сборка через `make docs` проверяет примеры. Публикация сайта
ожидает выхода пакета в PyPI.

## С чего начать

1. [Аудит и порядок работ](tasks/release-readiness.md) — что проверить в коде до измерений.
2. [Сессия решений](tasks/benchmarks/grilling.md) — открытые вопросы, варианты и рекомендации.
3. [Каталог бенчмарков](../benchmarks/README.md) — план пар, входы, проверки и границы времени.
4. [Протокол оптимизации](tasks/optimization/spec.md) — как оценивать каждый измеренный участок.

## Структура

- `CONTEXT.md` — словарь, границы и правила предметной области.
- `adr/` — архитектурные решения.
- `tasks/` — локальные спецификации и задачи.
- [README Ruxcel для GitHub и PyPI](tasks/readme/map.md) — [утверждённый вариант A](tasks/readme/variants/index.html#A), [исходный Markdown](tasks/readme/variants/A.md), требования и план реализации.
- [Состояние первого релиза](tasks/release-readiness.md) — аудит задач и очередь решений.
- `task-template.md` — шаблон отдельной задачи.
- `issue-tracker.md`, `triage-labels.md`, `domain.md` — настройки инженерных скиллов.
