# 47: Уточнить недостающие публичные сигнатуры

Type: grilling
Status: needs-info

## Goal

Закрыть неоднозначности публичного API до реализации оставшейся части
согласованного scope. Возможности уже входят в v1; заново выбирать их не нужно.
Ответы и рекомендации ниже не равнозначны: рекомендации пока не приняты.

## Blocking questions

### Q1 — Вложенные стили

Какие точные имена аргументов, допустимые значения и defaults должны иметь
Font, Fill, Border и Alignment? В spec перечислены свойства, но не полный
публичный constructor contract. Нужны также форма стороны Border и правила
чтения `UNSET` у разреженного Style.

Рекомендация: keyword-only immutable value objects, названия из spec, конечные
строковые значения для перечислимых свойств; до реализации записать таблицу
«аргумент / тип / допустимые значения / default». Для Border отдельно
согласовать представление стороны. Семантика UNSET/None/reset уже определена.

Зависимые задачи: [23](23-basic-style-and-number-formats.md),
[24](24-patch-style-and-named-styles.md).

### Q2 — Formula, Link и template options

Подтверждаем ли `Formula(expression, cached_value=...)` с отличием пропущенного
cache от пустого, `Link(url, display_text=None)` и возврат этих объектов из
`Cell.formula`/`Cell.link`? Какие scalar-типы принимает cached value? Как
включается formula render при compile/open_template?

Сейчас runtime возвращает строки (`src/lib.rs`, Cell.formula/Cell.link), а
spec требует expression/cache и display value. Рекомендация: immutable Formula
и Link с прежними строковыми shorthand при write; cache ограничить нативными
scalar-значениями без вложенных Formula/Link. Formula render включать одной
keyword-only настройкой, выключенной по умолчанию, одинаковой при compile и
open_template. Точные сигнатуры зафиксировать здесь до изменений stubs.

Зависимые задачи: [19](19-formula-values.md),
[20](20-link-and-excel-error-values.md), [38](38-template-scalar-rendering.md).
После ответа дополнить примеры safe literal rendering; требования запрета
подстановки внутри Excel string literal и отсутствия вычисления уже согласованы.

### Q3 — TableSpec

Какова публичная форма `column_formats`, полный набор функций/labels `totals`
и допустимых имён Table style? Spec содержит эти возможности и пример `sum`,
но не определяет весь набор входов. Runtime принимает произвольные totals
strings, а writer применяет только `sum`.

Рекомендация: column_formats как mapping header name → Excel format string;
totals как mapping header name → явно перечисленная функция, неизвестные
значения отклонять до mutation. Labels и custom formulas не добавлять без
отдельного подтверждения. Поддержку удаления Table и изменений headers/range
повторно не обсуждать — она уже согласована.

Зависимые задачи: [35](35-create-and-read-excel-table.md),
[36](36-edit-totals-and-sort-excel-table.md).

### Q4 — Сортировка matrix и DataFrame

Как согласовать `write_matrix(headers=True)` и SortKey по числовому индексу
из Implementation Decisions с правилом «TableSpec.sort_by — единственная
настройка сортировки»? Нужна ли сортировка без создания Table и какая база
числового индекса? Runtime SortKey принимает только строку, write_matrix не
имеет `headers` или независимого `sort_by`.

Рекомендация: оставить сортировку в TableSpec; подтвердить integer key как
1-based индекс колонки внутри входной таблицы, headers брать из TableSpec.
После ответа согласовать user stories, Implementation/Testing Decisions,
overview и stubs. До ответа это предложение, а не сокращение контракта.

Зависимые задачи: [28](28-range-row-column-and-matrix-write.md),
[31](31-arrow-pandas-and-polars-adapters.md),
[36](36-edit-totals-and-sort-excel-table.md).

## Exit criteria

- На каждый вопрос записан ответ; зависимые задачи можно разблокировать
  по отдельным ответам, не ожидая всей задачи 47.
- Spec/overview и соответствующие acceptance criteria согласованы с ответами.
- Глоссарий и ADR меняются только при принятом изменении терминов/решений.
