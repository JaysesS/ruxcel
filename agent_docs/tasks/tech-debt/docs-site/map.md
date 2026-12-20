# Сайт документации Ruxcel

[Итоговый прототип](prototypes/final/index.html) · [Галерея](prototypes/index.html) · [Спецификация](spec.md) · [Исследование](research.md) · [Проверка](verification.md#final) · [Решения](questions.md)

Отдельный локальный трекер [tech-debt/24](../issues/24-docs-site-design.md).
Начало работы — [план из 27 задач](#plan), включая [публикацию и версии](#pages).
Нумерация внутри этой папки своя. Источник статуса и зависимостей — файл задачи.
Внешние зависимости используют идентификатор фичи.

## Подготовка и история прототипов

| Задача | Blocked by | Status | Результат |
| --- | --- | --- | --- |
| [01. Выбрать сценарии и приёмы](issues/01-research.md) | none | resolved | [Обзор документации и Motion](research.md) |
| [02. Скопировать рецепт и проверить ячейку](issues/02-guide.md) | 01 | resolved | [Guides](prototypes/guide.html) с созданием, чтением и правкой |
| [03. Объяснить значение B2](issues/03-trace.md) | 01 | resolved | [Walkthrough](prototypes/trace.html) с управляемым входом |
| [04. Сравнить запись матрицы](issues/04-compare.md) | 01 | resolved | [Compare](prototypes/compare.html) с openpyxl и XlsxWriter |
| [05. Сопоставить варианты](issues/05-review.md) | 02, 03, 04 | resolved | [Галерея](prototypes/index.html), проверка и [список решений](questions.md) |
| [06. Выбрать оформление и место страниц](issues/06-direction.md) | 05 | resolved | [Первоначальные решения](issues/06-direction.md#answer) и [последующие уточнения](questions.md#revision) |
| [12. Объединить оформление и руководства](issues/12-dark-guides.md) | 02, 03, 04 | resolved | [Тёмные руководства](prototypes/hybrid.html) по ответу на Q1 |
| [26. Собрать единый прототип](issues/26-final-prototype.md) | 06, 12 | resolved | [Первая сборка](verification.md#initial-final), последующие изменения в задачах 27–32 |
| [27. Сосредоточить сравнения в Benchmarks](issues/27-benchmark-options.md) | 26 | resolved | [Три варианта представления](issues/27-benchmark-options.md#answer) |
| [28. Объединить Overview и Scaling](issues/28-combined-benchmarks.md) | 27 | resolved | [Общая страница Benchmarks](prototypes/final/index.html#benchmarks) и [проверка значений](verification.md#final) |
| [29. Убрать раздел Concepts](issues/29-remove-concepts.md) | 26 | resolved | [Четыре пункта меню](prototypes/final/index.html) |
| [30. Убрать Guides / Walkthrough](issues/30-remove-walkthrough.md) | 29 | resolved | [Пример Create](prototypes/final/index.html#guide/create) с кодом и листом, [проверка ссылок](verification.md#final) |
| [31. Зафиксировать финальный дизайн](issues/31-final-spec.md) | 30 | resolved | [Спецификация](spec.md) и [задачи внедрения](#plan) |
| [32. Обновить примеры](issues/32-bug-report.md) | 30 | resolved | [Отчёт о багах и кофе](prototypes/final/index.html#guide/create) |
| [41. Спланировать публикацию на GitHub Pages](issues/41-pages-plan.md) | 31 | resolved | [Публикация и версии](spec.md#publishing) и [задачи внедрения](#pages) |
| [48. Связать ячейки с кодом](issues/48-linked-preview.md) | 32 | resolved | [Утверждённое поведение](spec.md#linked-preview) и [проверка переходов](verification.md#linked-preview) |

<a id="plan"></a>
## План реализации в MkDocs

[Утверждённый интерфейс](prototypes/final/index.html) · [Условия публикации](spec.md#sources) · [Отчёт о проверке макета](verification.md#final)

Отдельная задача на дизайн [06](issues/06-direction.md) закрыта. В плане
**27 задач реализации**, включая разовое включение Pages сопровождающим.
Номера старых задач сохранены. Статус ready-for-agent
означает, что задача определена. Начинать её можно, когда все зависимости
в колонке Blocked by закрыты со статусом resolved.

1. **Можно начать сразу** — [07](issues/07-recipe.md) для общего примера,
   [33](issues/33-api-reference.md) для проверки API, [34](issues/34-benchmark-status.md)
   для страницы методики и [42](issues/42-docs-actions-check.md) для проверок в Actions.
2. **После Create** доступны Read, Edit, Templates, семь коротких примеров
   и шесть вариантов ввода в четырёх задачах интеграции. Сценарии Read и Edit
   независимо используют результат Create.
3. **Сайт целиком** — 35 связывает первый скрипт и методику с главной,
   36 добавляет общую навигацию и поиск. Каждый пример проверяется на целевом
   пакете и в собранном сайте по [общим критериям](spec.md#checks).
4. **Первая приёмка** — 40 включает проверку выбора версии и однократную автоматическую сверку
   скриншотов. Дальше остаются проверки API, примеров и поведения сайта.
   [Публикация пакета на PyPI](../../excel-engine/issues/42-publish-first-release-to-pypi.md)
   нужна для публичного выпуска сайта, локальная приёмка возможна до неё.
5. **Измерения** — 11 ждёт [сводку W1](../../benchmarks/issues/08-write-report.md)
   и готовую страницу 34. Числа становятся публичными только после проверки
   допустимости публикации. До этого в разделе остаются статус и методика.
   Результаты W1 не блокируют приёмку 40 и первый публичный выпуск 46.

**Ограничение приёмки API.** До закрытия расхождения
[LoadLimits](verification.md#contract-check) возможна работа над задачей 33.
В задаче 40 обязательна повторная проверка решения Q5 на целевом пакете.

| Задача | Blocked by | Status | Наблюдаемый результат |
| --- | --- | --- | --- |
| [07. Связать первый исполнимый рецепт с листом](issues/07-recipe.md) | 32, [tech-debt/10](../issues/10-write-user-docs-and-examples.md) | resolved | Выполненный код создаёт bugs.xlsx, все 12 значений совпадают с листом Bugs · [Проверка](issues/07-recipe.md#answer) |
| [33. Найти достоверную сигнатуру в API Reference](issues/33-api-reference.md) | 30, [tech-debt/09](../issues/09-build-generated-api-docs.md) | resolved | Сгенерированный API проверен на установленном пакете, включая перегрузки · [Проверка](issues/33-api-reference.md#answer) |
| [34. Открыть Benchmarks до появления результатов W1](issues/34-benchmark-status.md) | 30 | resolved | Статус и методика W1 без тестовых чисел · [Проверка](issues/34-benchmark-status.md#answer) |
| [35. Пройти от Home до первого XLSX](issues/35-first-workbook.md) | 07, 34 | resolved | Домашняя страница и Getting Started используют исполнимый пример Create · [Проверка](issues/35-first-workbook.md#answer) |
| [36. Найти руководство и метод через меню и поиск](issues/36-navigation-search.md) | 33, 35 | resolved | Четыре раздела, клавиатура и переход к найденному методу или примеру · [Проверка](issues/36-navigation-search.md#answer) |
| [37. Прочитать число и текст из отчёта Bugs](issues/37-read-workbook.md) | 07 | resolved | Read возвращает 24.0 и CSS gremlin из исходной книги · [Проверка](issues/37-read-workbook.md#answer) |
| [38. Исправить ошибку на единицу в копии книги](issues/38-edit-workbook.md) | 07 | resolved | В копии 25 заявок, в исходной книге 24 · [Проверка](issues/38-edit-workbook.md#answer) |
| [39. Получить новый отчёт из Template](issues/39-render-template.md) | 07 | resolved | Подстановка контекста в report.xlsx и независимый повторный render · [Проверка](issues/39-render-template.md#answer) |
| [13. Создать Workbook и Worksheet](issues/13-create.md) | 07 | resolved | Один пустой лист Bugs · [Проверка](issues/13-create.md#answer) |
| [14. Записать отдельные ячейки](issues/14-cells.md) | 07 | resolved | Число 24 в B2 и CSS gremlin в A3 · [Проверка](issues/14-cells.md#answer) |
| [15. Записать формулу](issues/15-formula.md) | 07 | resolved | Формула суммы Reports и отдельная проверка кеша · [Проверка](issues/15-formula.md#answer) |
| [16. Оформить заголовок и числа](issues/16-style.md) | 07 | resolved | Заголовок и числовой формат Coffees · [Проверка](issues/16-style.md#answer) |
| [19. Создать Excel Table](issues/19-table.md) | 07 | resolved | Excel Table BugStats и её автофильтр · [Проверка](issues/19-table.md#answer) |
| [20. Настроить разметку листа](issues/20-layout.md) | 07 | resolved | Объединённый заголовок, ширина колонки и закрепление строк · [Проверка](issues/20-layout.md#answer) |
| [21. Получить XLSX в памяти](issues/21-memory.md) | 07 | resolved | Повторное открытие XLSX bytes без файла · [Проверка](issues/21-memory.md#answer) |
| [22. Показать экспорт pandas DataFrame](issues/22-pandas.md) | 07 | resolved | Проверены заголовки, индекс, пропуск C3 и типы · [Проверка](issues/22-pandas.md#answer) |
| [23. Показать экспорт Apache Arrow](issues/23-arrow.md) | 07 | resolved | Совпадают результаты Table и RecordBatch · [Проверка](issues/23-arrow.md#answer) |
| [24. Показать экспорт Polars DataFrame](issues/24-polars.md) | 07 | resolved | Сохранены порядок колонок, типы и пропуски · [Проверка](issues/24-polars.md#answer) |
| [25. Показать запись NumPy и memoryview](issues/25-buffers.md) | 07 | resolved | Оба буфера заполняют B2:C4 без заголовков · [Проверка](issues/25-buffers.md#answer) |
| [40. Принять первую сборку документации](issues/40-first-acceptance.md) | 13, 14, 15, 16, 19, 20, 21, 22, 23, 24, 25, 37, 38, 39, 43 | ready-for-agent | Проверки пакета, 17 скриптов, навигации по версиям и однократное сравнение с эталоном |
| [11. Показать результаты W1 в разделе Benchmarks](issues/11-w1.md) | 34, [benchmarks/08](../../benchmarks/issues/08-write-report.md) | ready-for-agent | Overview и Scaling на одной странице после допуска публичных пар W1 |

<a id="pages"></a>
## Публикация и версии

[Правила публикации](spec.md#publishing) можно проверить до выхода пакета.
Задачи 42–45 выполняются на пробных сборках. После приёмки сайта в задаче 40
и выхода пакета в [excel-engine/42](../../excel-engine/issues/42-publish-first-release-to-pypi.md)
сопровождающий один раз включает Pages в задаче 46. Дальше сайт обновляется
автоматически. Задача 47 отвечает за обновление уже выпущенной документации
после допуска измерений W1.

| Задача | Blocked by | Status | Наблюдаемый результат |
| --- | --- | --- | --- |
| [42. Проверять документацию в GitHub Actions](issues/42-docs-actions-check.md) | 31 | claimed | PR и обе ветки проходят проверки MkDocs, API и примеров без доступа PR к публикации |
| [43. Выбрать версию сайта и сохранить контекст](issues/43-version-navigation.md) | 36 | ready-for-agent | Переключатель сохраняет доступную страницу и якорь, поиск ограничен выбранной версией |
| [44. Подготовить документацию подтверждённого релиза PyPI](issues/44-pypi-release-docs.md) | 42 | ready-for-agent | Сверка после обновления main и по расписанию обнаруживает релиз и проверяет его wheel |
| [45. Автоматически обновлять dev, latest и архив в GitHub Pages](issues/45-pages-deploy.md) | 43, 44 | ready-for-agent | Сборка сохраняет старые версии, повторный запуск и восстановление проверены |
| [46. Включить GitHub Pages и проверить первый публичный выпуск](issues/46-enable-pages.md) | 40, 45, [excel-engine/42](../../excel-engine/issues/42-publish-first-release-to-pypi.md) | ready-for-human | Сопровождающий проверил доступность опубликованных версий и автоматическое обновление |
| [47. Обновить Benchmarks после приёмки W1](issues/47-publish-verified-benchmarks.md) | 11, 45 | ready-for-agent | Подтверждённые результаты относятся к измеренной версии и попадают в latest только при совпадении версий |

## Снятые задачи

| Задача | Blocked by | Status | Причина |
| --- | --- | --- | --- |
| [08. Проследить запись и чтение B2](issues/08-walkthrough.md) | 07 | wontfix | [Walkthrough удалён](issues/30-remove-walkthrough.md#answer) |
| [09. Сопоставить Ruxcel с openpyxl](issues/09-first-pair.md) | 07 | wontfix | Снято по решению о Benchmarks |
| [10. Переключать библиотеки](issues/10-switch-peer.md) | 09 | wontfix | Снято по решению о Benchmarks |
| [17. Сравнить чтение XLSX с openpyxl](issues/17-read.md) | 09 | wontfix | Снято по решению о Benchmarks |
| [18. Сравнить правку XLSX с openpyxl](issues/18-edit.md) | 09 | wontfix | Снято по решению о Benchmarks |
