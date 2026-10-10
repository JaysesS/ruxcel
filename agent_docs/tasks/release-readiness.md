# Ruxcel 0.1.0 — состояние после сверки 2026-09-13

Обновление 2026-10-10: [tech-debt/01](tech-debt/issues/01-public-stub-docstrings.md)
и [tech-debt/04](tech-debt/issues/04-add-mit-license.md) выполнены; шаги 4 и 6
ниже актуализированы. Таблица и остальной аудит — срез 2026-09-13.

До первого релиза остаётся реализация обещанных возможностей и исправление
нарушений контракта, затем полная приёмка и упаковка. Прежнее состояние
«осталось опубликовать» не подтверждается кодом. Scope ADR-0001, MIT, имя
`ruxcel` и версия `0.1.0` сохранены; решения владельца от 2026-09-20
зафиксированы в задачах.

## Состояние трекера

| Фича | resolved | ready-for-agent | ready-for-human | needs-info | Всего |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Excel Engine](excel-engine/map.md) | 24 | 21 | 2 | 0 | 47 |
| [Bug fixes](bug-fixes/map.md) | 22 | 0 | 0 | 0 | 22 |
| [Benchmarks](benchmarks/map.md) | 0 | 0 | 0 | 2 | 2 |
| [Optimization](optimization/map.md) | 0 | 0 | 0 | 3 | 3 |
| [Tech debt](tech-debt/map.md) | 8 | 5 | 0 | 0 | 13 |
| **Всего** | **54** | **26** | **2** | **5** | **87** |

Это количество задач, не процент готовности: задачи различаются по размеру,
а в resolved входят исторические аудиты. needs-info включает как сами вопросы,
так и задачи, закрытие которых зависит от ответов. ready-for-agent требует
проверки технических Blocked by перед началом.

Переоткрыты **20** задач Excel Engine: 18–21, 23–29, 31, 34–40, 43.
Ранее выполненная часть сохранена в задачах; критерии требуют повторной приёмки.
В задачи с блокирующими вопросами добавлены ссылки на конкретные пункты.

Новые задачи: bug-fixes/18–19 (1904 и typing), а также добавленные после аудита
21 (serial вне Python range) и 22 (пустой scan_batches); excel-engine/45–47 (матрица сред,
ручная приёмка, сигнатуры API), tech-debt/06–13 (аудит, границы ядра и
генерируемая пользовательская документация).
Дефекты Table lifecycle, Pivot clear и точности datetime расширяют существующие
bug-задачи; повторные задачи на те же исправления не созданы.

## Что уже есть

- Сборка wheel/sdist и проверки установленного пакета, базовый Workbook I/O,
  явные листы и Cell API, простые scalar values.
- Создание и чтение базовых XLSX, NumPy/memoryview, Arrow/pandas/Polars adapters,
  streaming RowBatch, начальные Formula groups и Template blocks.
- Тесты публичного API, typing и отдельные ZIP/XML проверки.

Наличие метода или теста не доказывает весь scope create/read/edit/render:
ниже зафиксированы конкретные недостающие части.

## Основные расхождения со спецификацией

| Область | Что не завершено | Доказательство в текущем коде | Где продолжать |
| --- | --- | --- | --- |
| Style | Direct number_format, bold и color сериализуются; нет полного чтения, Fill/Border/Alignment/UNSET/default | `StyleData`, `FontData`, `from_xlsx`, src/lib.rs:194, 200, 2153 | engine/23–24 |
| Formula/Link | Link пока строка без display text | `CellValue`, `Cell.link`, src/lib.rs | engine/19–20 |
| Range/batch | Нет обязательных lazy blocks, Range.merge/named style | Range methods, `cell_value_from_python`, src/lib.rs | engine/28–29 |
| Table | Нет delete/column_formats | ExcelTable, `build_xlsx`, src/lib.rs:898, 1971 | engine/35–36 |
| Pivot | Нужны sortState и ручная desktop-приёмка | `read_pivots`, `patch_xlsx`, src/lib.rs; tests/e2e/installed/workbook.py | engine/37, 46 |
| Template | Нет open_template/formula render option, typed replacements и serialизации repeating rows opened package | Template methods, `patch_xlsx`, src/lib.rs | engine/38–39 |
| Typing | Runtime и `ruxcel.pyi` синхронизированы для `time`, `scanner.close`, `TableSpec.sort_by` и dataframe inputs; полная приёмка API остаётся в engine/40 и engine/43 | ruxcel.pyi, tests/e2e/typecheck | engine/40, 43 |
| Приёмка | ZIP/XML test — простой text case; desktop результатов и baseline нет; save ошибки не по контракту | tests/e2e/installed/workbook.py:599; src/lib.rs:530 | engine/40, 46 |
| Архитектура | Python boundary ещё владеет path I/O, batch orchestration и Template workflow; final cutover не завершён | src/lib.rs path open, scan_batches, Template | tech-debt/07, 18, 19; engine/44 Q3 |

Источники: [runtime](../../src/lib.rs), [stubs](../../ruxcel.pyi),
[API tests](../../tests/e2e/installed/workbook.py),
[spec](excel-engine/spec.md), [CONTEXT](../CONTEXT.md), [ADR](../adr/).

[bug-fixes/02](bug-fixes/issues/02-open-edit-write-cells-and-types.md) решена:
patcher поддерживает новые ячейки и все публичные value types; ограничения
XML-представления и URI parts устранены в задачах 08 и 12.

[bug-fixes/03](bug-fixes/issues/03-open-edit-clear-then-write.md) решена:
`Worksheet.clear()` удаляет пакетные data/layout/Table parts и применяет
последующие write-операции.

## Ответы владельца — текущий раунд

Принятые решения сохранены в задачах; открыто только отдельное обсуждение
benchmark-методик и ZIP policy.

| Решение | Вопросы | Что разблокирует |
| --- | --- | --- |
| Публичные сигнатуры | [47](excel-engine/issues/47-public-api-decisions.md) — resolved | Недостающий API и зависимая полная приёмка |
| Ресурсный предел fill | [bug-fixes/17](bug-fixes/issues/17-range-fill-limit.md) — 1_000_000 ячеек на операцию | Безопасное исправление fill и engine/29 |
| Правообладатель MIT | [tech-debt/04 Q1](tech-debt/issues/04-add-mit-license.md#q1--copyright-notice) — `Copyright (c) 2026 Vladislav Olshansky` | LICENSE и release metadata готовы |
| Матрица сред | [45](excel-engine/issues/45-release-support-matrix.md) — resolved | Набор wheel/чистых установок и desktop Excel на Windows 11 |
| Барьер выпуска | [44](excel-engine/issues/44-production-release-gate.md) — resolved | Политика регрессий, роль сравнений, независимый IR до 0.1.0 |
| Методика измерений | [benchmarks/01](benchmarks/issues/01-write-benchmark-method.md), [02](benchmarks/issues/02-multisheet-io-benchmark-method.md), [ZIP policy](optimization/issues/03-zip-compression-policy.md) | Сравнительный runner и optional оптимизации |

Первые пять строк относятся к пути к релизу. Последняя не становится
автоматическим production blocker: её роль определена в 44 Q2. При этом
внутренние baseline памяти/времени уже обязательны по spec независимо от
публичного сравнения с конкурентами.

После решений обновлены spec, overview, глоссарий и triage-статусы. Полная
реализация и приёмка остаются отдельными задачами.

## Ближайшие шаги до релиза

1. **Зафиксировать решения выше. Одновременно исправлять определённые баги.**
   [bug-fixes/02](bug-fixes/issues/02-open-edit-write-cells-and-types.md)
   и [bug-fixes/03](bug-fixes/issues/03-open-edit-clear-then-write.md) решены;
   устойчивость editing обеспечена задачами 08 и 12.
   Stub docstrings tech-debt/01 выполнены.
2. **Завершить editing и сохранность данных.** После общей обработки XML/parts
   проверить clear/merge/layout, structural edits, Table/Pivot lifecycle,
   затем Template lifecycle. Исправления — в bug-fixes, приёмка возможностей —
   в переоткрытых Excel Engine issues.
3. **Реализовать оставшийся согласованный API.** Полный Style, Formula/Link,
   Range/WriteBlock, Table и Template; синхронизировать stubs и примеры.
   Сохранить немедленную видимость и валидацию операций. Optional scalar
   coalescing не заменяет обязательные lazy style-blocks.
4. **Собрать пользовательскую документацию.** Статический API Reference
   [tech-debt/09](tech-debt/issues/09-build-generated-api-docs.md) на основе
   docstrings [tech-debt/01](tech-debt/issues/01-public-stub-docstrings.md) готов; затем
   выполнить [tech-debt/10](tech-debt/issues/10-write-user-docs-and-examples.md).
   Локальная docs build не добавлена в Blocked by для PyPI-релиза; публичная
   публикация сайта ожидает шага 7.
5. **Пройти общую приёмку 40 и ручную 46.** Полная автоматическая матрица на
   валидных fixtures; release baseline; desktop Excel без repair dialog,
   пересчёт Formula, refresh Pivot и fixture поведения insert_rows.
   Оформить решение/результат tech-debt/07. Каждый результат привязан к ревизии.
6. **Подготовить артефакты 41.** Подтверждённый MIT notice уже добавлен;
   собрать wheel/sdist по матрице 45, проверить metadata/typing/README и чистую
   установку, затем TestPyPI. Пробную упаковку можно делать раньше, но закрыть
   41 можно только на итоговом candidate после приёмки.
7. **Опубликовать 42 владельцем.** После 41 и принятых условий 44 — production
   PyPI и независимый install/import smoke-check. Публикация не выполнялась.

Дата релиза пока не оценена: объём недостающего API существенный, а вопросы и
результаты приёмки ещё открыты. Процент готовности или срок без этих данных
были бы предположением.

## Границы проверки

Это статический аудит всех пяти specs/maps и исходных 71 issue с проверкой
связанных участков runtime/stubs/tests; после последующей синхронизации планов
итоговый трекер содержит 87 задач.
Наличие тестов отмечено; 2026-09-13 дополнительно проходят `cargo check --tests`
и `cargo test --lib --no-default-features`, а также
`tests/e2e/test_installed_typing.py`. Полный Python test suite, benchmarks,
desktop Excel и внешние PyPI/TestPyPI состояния не проверялись. Соседний
benchmark-репозиторий не читался; вывод об отсутствии
runner/результатов относится только к текущему репозиторию.

Изменены документация и Cargo manifest; код библиотеки и тестов не менялся. Проверены ссылки,
статусы, номера зависимостей, отсутствие циклов и соответствие карт issue-файлам.

Название коммита: `docs: reconcile feature tasks and first release blockers`.
