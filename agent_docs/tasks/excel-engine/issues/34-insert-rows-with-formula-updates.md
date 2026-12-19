# 34: Вставка строк с обновлением formulas

Type: task
Status: resolved
Blocked by: 33, bug-fixes/13, bug-fixes/30, bug-fixes/31

## What to build

Пользователь может вставить целые строки и получить корректно обновлённые поддерживаемые A1-ссылки в formulas.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0004](../../../adr/0004-formula-aware-row-insertion.md) и [глоссарий Ruxcel](../../../CONTEXT.md). `insert_rows` требует `commit()`; внешние workbook-ссылки, 3D и нераспознанные formula-конструкции должны отказать до изменения.

## Acceptance criteria

- [x] Вставка обновляет A1 ranges и absolute/mixed ссылки по контракту.
- [x] Неподдерживаемая формула или пересечение Table/Pivot output оставляет Workbook неизменным.

## Предыдущая реализация

`Worksheet.insert_rows(row, count=1, format_from="above")` сдвигает строки,
direct styles, row heights, freeze panes, merges и поддерживаемые A1 formulas.
Перед structural edit нужен `Workbook.commit()`; внешние, 3D и
нераспознанные formula-конструкции отклоняются до изменения. Отдельно
зафиксирована проблема сохранения structural edit в `open_edit` —
`bug-fixes/13`.

## Аудит 2026-09-11

Сдвиг IR не переносится patcher-ом в open_edit; отсутствует нормативный desktop fixture для merge/hyperlink/freeze insertion.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Остаток на 2026-12-17

[13](../../bug-fixes/issues/13-open-edit-insert-rows.md) и выбор среды
[45](45-release-support-matrix.md#comments) завершены. Отдельно проверить
[синтаксис ссылок](../../bug-fixes/issues/30-insert-row-reference-tokens.md),
[межлистовые ссылки](../../bug-fixes/issues/31-open-edit-insert-dependent-sheets.md)
и [наследование Style](../../bug-fixes/issues/38-insert-source-style.md)
до замеров. Финальный результат сверить с [46](46-desktop-excel-acceptance.md)
для вставки перед, внутри и после merge, hyperlink и freeze panes.
При расхождении исправить код и повторить приёмку до baseline.

## Comments

2026-12-19 · По решению владельца ручная приёмка отложена и снята
из зависимостей этой задачи. В E34 проверяем обновление A1-ссылок,
наследование стилей и атомарность отказов. Сверка вставок перед, внутри
и после merge, hyperlink и freeze panes с нормативным образцом desktop
Excel остаётся в [E46](46-desktop-excel-acceptance.md).

2026-12-19 · К передаче работы проверены закрытые E33, B13, B30,
B31 и B38. SHA-256 исходных файлов совпадает с E50 (`4f8a69497911…`),
в `target/ruxcel-check` доступен Ruxcel 0.1.0 под CPython 3.14.0.
Целевые тесты E34 в этом проходе ещё не запускались. Продолжить
с `target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'insert or row_shift'`,
проверить покрытие обоих критериев, включая неизменность книги при
пересечении Table и Pivot output.

## Answer

2026-12-19 · Автоматическая часть проверена на Linux x86_64 с CPython
3.14.0. Сверены SHA-256 исходников и байты установленного release wheel
из [E50](50-code-acceptance.md#answer), сборка `4f8a69497911`.
В [тестах публичного API](../../../../tests/e2e/installed/workbook.py)
добавлены четыре проверки `test_insert_rows_inside_table_preserves_data_and_dependent_formula`.
В новой и открытой книге при вставке двух строк внутри Sales получен
ValueError. Ссылка на таблицу жива, диапазон A1:A3, значения и зависимая
формула Summary сохранены в памяти, OOXML и после открытия.

В `test_insert_rows_shifts_only_a1_references` проверены абсолютные и
смешанные ссылки, экранирование имён, ссылки на другие листы и сохранность
структурированных ссылок. Проверены стили, высоты, shared и array formulas,
повторный save, отказы для внешних и 3D-ссылок и сохранность предыдущих
правок. В `test_pivot_output_tracks_repeated_row_insertion` пересечение
смещённой области вывода отклонено до изменений. Диапазон A7:B10 и связи
сохранились при двух сериализациях и после открытия.

```bash
target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/workbook.py -k 'insert or row_shift or pivot or shared_formula or last_row or dependent or unsafe_formula' --tb=short -rs
target/ruxcel-check/bin/python -m mypy --strict tests/e2e/installed/workbook.py
target/ruxcel-check/bin/pre-commit run ruff-check --files tests/e2e/installed/workbook.py
```

436 passed без пропусков. Строгий mypy и Ruff прошли. Дополнительно
пройдены 291 пример по именам insert/row_shift и всем 71 функциям с прямым
вызовом insert_rows. Подборки пересекаются. Сверка поведения desktop Excel
для merge, гиперссылок и закрепления остаётся в [E46](46-desktop-excel-acceptance.md#answer).
