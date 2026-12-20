# Документация для разработки Ruxcel

[Глоссарий и границы модели](CONTEXT.md) · [Архитектурные решения](adr/) · [Работа с задачами](issue-tracker.md)

## Первый выпуск

[Состояние и ограничения](tasks/release-readiness.md) · [Чек-лист владельца](tasks/owner-checklist.md) · [Публикация документации](tasks/tech-debt/docs-site/publishing.md)

## Карты задач

| Область | Что здесь искать |
| --- | --- |
| [Исправления](tasks/bug-fixes/map.md) | Воспроизведение ошибок и регрессионные тесты |
| [Оптимизация](tasks/optimization/map.md) | Сравнение ревизий Ruxcel и критерии принятия |
| [Бенчмарки](tasks/benchmarks/map.md) | Методика парных измерений, ограничения больших входов |
| [Excel Engine](tasks/excel-engine/map.md) | Контракты API, проверка в Excel и выпуск пакета |
| [Сопровождение](tasks/tech-debt/map.md) | Архитектура и инфраструктура |
| [README](tasks/readme/map.md) | Проверки на GitHub и в описании PyPI |
| [Сайт](tasks/tech-debt/docs-site/map.md) | MkDocs, версии и GitHub Pages |

История закрытых задач до очистки доступна в Git на ревизии `61c24ea`.
Например, `git ls-tree -r --name-only 61c24ea agent_docs/tasks/bug-fixes/issues`
покажет прежние имена файлов. Выбранный файл можно прочитать через
`git show 61c24ea:agent_docs/tasks/bug-fixes/issues/108-classic-zip-output.md`.
