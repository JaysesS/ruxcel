# README Ruxcel — карта задач

[Принятый вариант A · Обложка](variants/index.html#A) · [Исходный Markdown](variants/A.md) · [Спецификация](spec.md) · [Текущий README](../../../README.md)

20 декабря 2026 года владелец выбрал A целиком. Эталон определяет
[обложку](variants/assets/cover.svg), [статусы](variants/assets/status.svg),
первый запуск и порядок разделов. [Исследование](research.md) и
[галерея](variants/index.html#all) сохранены для истории.

<a id="plan"></a>
## План реализации

Локальные проверки [01](issues/01-redesign-readme.md#answer) и
[07](issues/07-portable-readme.md#answer) завершены на 1adccb8. Ожидается
проверка доступности ресурсов без авторизации и рендеринга на GitHub.

Общий результат описан в [задаче 01](issues/01-redesign-readme.md).
Работа по ней распределена между задачами 04–07. Установка из исходников
и обе заглушки позволяют принять первый README до публикации пакета и сайта.

1. **Начать независимо** можно с 04, 05 и 06. Каждая задача отвечает за свой сценарий чтения README.
2. **Сверить весь README с A** в 07 после 04, 05 и 06. Проверить внутренние переходы и отображение описания собранного пакета.
3. **Заменить заглушки по мере готовности** в 08 и 09. У каждой задачи свой внешний результат. Обновление одной ссылки не требует завершения второй задачи.

| Задача | Blocked by | Status | Результат |
| --- | --- | --- | --- |
| [04. Создать первый отчёт по варианту A](issues/04-cover-quickstart.md) | none | resolved | Установка из исходников → bugs.xlsx и сверка A1:C4 · [Проверка](issues/04-cover-quickstart.md#answer) |
| [05. Выбрать сценарий и экспортировать таблицу](issues/05-guides-and-inputs.md) | none | resolved | Проверенные сценарии, четыре табличных входа и ссылки на API · [Проверка](issues/05-guides-and-inputs.md#answer) |
| [06. Сохранить инструкции для участников проекта](issues/06-contributing.md) | none | resolved | Краткий Contributing и доступные инструкции сборки и проверок · [Проверка](issues/06-contributing.md#answer) |
| [07. Открыть вариант A на GitHub и в описании пакета](issues/07-portable-readme.md) | 04, 05, 06 | ready-for-human | Одна версия README с проверенными переходами и описанием дистрибутива |
| [08. Перейти от установки из исходников к выпуску в PyPI](issues/08-pypi-install.md) | 07, [excel-engine/42](../excel-engine/issues/42-publish-first-release-to-pypi.md) | ready-for-agent | Доступная установка базового пакета и extras из PyPI |
| [09. Перейти из README к опубликованным Guides и API](issues/09-published-guides.md) | 07, [tech-debt/docs-site/46](../tech-debt/docs-site/issues/46-enable-pages.md) | ready-for-agent | Проверенные адреса стабильных Guides, Create и API Reference |

## Общая задача и подготовка

| Задача | Blocked by | Status | Результат |
| --- | --- | --- | --- |
| [01. Обновить README для GitHub и PyPI](issues/01-redesign-readme.md) | none | ready-for-human | [План внедрения A](#plan) |
| [02. Сравнить варианты в стиле документации](issues/02-variants.md) | none | resolved | [Проверка прототипов](issues/02-variants.md#answer) |
| [03. Закрепить вариант A и подготовить план](issues/03-approve-cover.md) | 02 | resolved | [Решение владельца](issues/03-approve-cover.md#answer) |

Исходный README создан в [tech-debt/02](../tech-debt/issues/02-readme-for-users-and-contributors.md).
