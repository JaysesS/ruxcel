# Ruxcel 0.1.0 — состояние после аудита 2026-09-11

До первого релиза остаётся реализация обещанных возможностей и исправление
нарушений контракта, затем полная приёмка и упаковка. Прежнее состояние
«осталось опубликовать» не подтверждается кодом. Scope ADR-0001, MIT, имя
`ruxcel` и версия `0.1.0` сохранены; новые рекомендации ещё не приняты владельцем.

## Состояние трекера

| Фича | resolved | ready-for-agent | needs-info | Всего |
| --- | ---: | ---: | ---: | ---: |
| [Excel Engine](excel-engine/map.md) | 18 | 7 | 22 | 47 |
| [Bug fixes](bug-fixes/map.md) | 10 | 12 | 0 | 22 |
| [Benchmarks](benchmarks/map.md) | 0 | 0 | 2 | 2 |
| [Optimization](optimization/map.md) | 0 | 0 | 3 | 3 |
| [Tech debt](tech-debt/map.md) | 6 | 3 | 2 | 11 |
| **Всего** | **34** | **22** | **29** | **85** |

Это количество задач, не процент готовности: задачи различаются по размеру,
а в resolved входят исторические аудиты. needs-info включает как сами вопросы,
так и задачи, закрытие которых зависит от ответов. ready-for-agent требует
проверки технических Blocked by перед началом.

Переоткрыты **23** задачи Excel Engine: 07–09, 18–21, 23–29, 31, 34–40, 43.
Ранее выполненная часть сохранена в задачах; критерии требуют повторной приёмки.
В задачи с блокирующими вопросами добавлены ссылки на конкретные пункты.

Новые задачи: bug-fixes/18–19 (1904 и typing), а также добавленные после аудита
21 (serial вне Python range) и 22 (пустой scan_batches); excel-engine/45–47 (матрица сред,
ручная приёмка, сигнатуры API), tech-debt/06–11 (аудит, границы ядра и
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
| Read-only | Worksheet из ReadWorkbook изменяем | `ReadWorkbook.worksheet`, src/lib.rs:3141 | bug-fixes/10; engine/07–09 |
| XLSX editing | Layout, XML и part URI обрабатываются неполно | `patch_xlsx`, `patch_cell`, src/lib.rs:2554, 2678 | bug-fixes/08–09, 12–13 |
| Style | Direct number_format, bold и color сериализуются; нет полного чтения, Fill/Border/Alignment/UNSET/default | `StyleData`, `FontData`, `from_xlsx`, src/lib.rs:194, 200, 2153 | engine/23–24 |
| Formula/Link | Строки вместо value objects с cache/display text | `CellValue`, `Cell.formula/link`, src/lib.rs:239, 5994 | engine/19–20; bug-fixes/11 |
| Dates/defaults | Workbook не учитывает 1904; serial вне Python range не остаётся NUMBER | `serial_to_datetime`, `build_xlsx`, src/lib.rs:6397, 1935 | bug-fixes/18, 21; engine/18, 43 |
| Range/batch | Нет обязательных lazy blocks, Range.merge/named style; общий batch scalar converter не покрывает даты и streaming не возвращает строки | Range methods, `cell_value_from_python`, src/lib.rs:5551, 4929 | engine/28–29; bug-fixes/17, 22 |
| Table | Нет delete/column_formats; style/totals/изменённые headers и parts сериализуются неполно | ExcelTable, `build_xlsx`, src/lib.rs:898, 1971 | engine/35–36; bug-fixes/14 |
| Pivot | Не полны range/output dependencies и удаление parts; fixture без целого Pivot package | `read_pivot_sources`, src/lib.rs:2830; tests/e2e/installed/workbook.py:405 | engine/37; bug-fixes/15 |
| Template | Нет open_template/formula render option и полных typed replacements; теряется origin | Template methods, src/lib.rs:1024 | engine/38–39; bug-fixes/16 |
| Typing | Нет time overload, scanner.close и sort_by setter; часть входов слишком широкая | ruxcel.pyi против src/lib.rs:864, 1680, 3647 | bug-fixes/19; engine/43 |
| Приёмка | ZIP/XML test — простой text case; desktop результатов и baseline нет; save ошибки не по контракту | tests/e2e/installed/workbook.py:599; src/lib.rs:530 | engine/40, 46 |
| Архитектура | IR содержит backend I/O и PyO3-dependent methods вопреки Implementation Requirements | WorkbookState impl, src/lib.rs:1885–2173 | tech-debt/07; engine/44 Q3 |

Источники: [runtime](../../src/lib.rs), [stubs](../../ruxcel.pyi),
[API tests](../../tests/e2e/installed/workbook.py),
[spec](excel-engine/spec.md), [CONTEXT](../CONTEXT.md), [ADR](../adr/).

[bug-fixes/02](bug-fixes/issues/02-open-edit-write-cells-and-types.md) решена:
patcher поддерживает новые ячейки и все публичные value types. Оставшиеся
ограничения XML-представления и URI parts отражены в задачах 08 и 12.

[bug-fixes/03](bug-fixes/issues/03-open-edit-clear-then-write.md) решена:
`Worksheet.clear()` удаляет пакетные data/layout/Table parts и применяет
последующие write-операции.

## Ответы владельца — текущий раунд

Вопросы сохранены в задачах, задавать их заново в чате не требуется.

| Решение | Вопросы | Что разблокирует |
| --- | --- | --- |
| Публичные сигнатуры | [47 Q1, Q3–Q4](excel-engine/issues/47-public-api-decisions.md): стили; TableSpec; сортировка. Formula/Link/Template определены в Q2 | Недостающий API и зависимая полная приёмка |
| Ресурсный предел fill | [bug-fixes/17](bug-fixes/issues/17-range-fill-limit.md) — 1_000_000 ячеек на операцию | Безопасное исправление fill и engine/29 |
| Правообладатель MIT | [tech-debt/04 Q1](tech-debt/issues/04-add-mit-license.md#q1--copyright-notice) | LICENSE и release metadata |
| Матрица сред | [45 Q1–Q2](excel-engine/issues/45-release-support-matrix.md) | Набор wheel/чистых установок и исполнитель desktop Excel |
| Барьер выпуска | [44 Q1–Q3](excel-engine/issues/44-production-release-gate.md) | Политика регрессий, роль сравнений, срок независимого ядра |
| Методика измерений | [benchmarks/01](benchmarks/issues/01-write-benchmark-method.md), [02](benchmarks/issues/02-multisheet-io-benchmark-method.md), [ZIP policy](optimization/issues/03-zip-compression-policy.md) | Сравнительный runner и optional оптимизации |

Первые пять строк относятся к пути к релизу. Последняя не становится
автоматическим production blocker: её роль ещё решается в 44 Q2. При этом
внутренние baseline памяти/времени уже обязательны по spec независимо от
публичного сравнения с конкурентами.

После ответов обновляются spec/примеры/stubs и снимаются соответствующие
needs-info. Задача 47 допускает ответы по отдельным Q: отвечать на всю группу,
чтобы разблокировать одну область, не требуется. Новые зависимости вопросов
выясняются после ответов; этот аудит не объявляет все будущие решения закрытыми.

## Ближайшие шаги до релиза

1. **Зафиксировать решения выше. Одновременно исправлять определённые баги.**
   [bug-fixes/02](bug-fixes/issues/02-open-edit-write-cells-and-types.md)
   и [bug-fixes/03](bug-fixes/issues/03-open-edit-clear-then-write.md) решены;
   уже можно брать 04, 07, 10, 18, 19. Для устойчивости editing
   остаются 12 и 08.
   Stub docstrings tech-debt/01 также не требуют нового решения.
2. **Завершить editing и сохранность данных.** После общей обработки XML/parts
   проверить clear/merge/layout, structural edits, Table/Pivot lifecycle,
   затем Template origin. Исправления — в bug-fixes, приёмка возможностей —
   в переоткрытых Excel Engine issues.
3. **Реализовать оставшийся согласованный API.** Полный Style, Formula/Link,
   Range/WriteBlock, Table и Template; синхронизировать stubs и примеры.
   Сохранить немедленную видимость и валидацию операций. Optional scalar
   coalescing не заменяет обязательные lazy style-blocks.
4. **Собрать пользовательскую документацию.** После
   [bug-fixes/19](bug-fixes/issues/19-complete-installed-type-contract.md) и
   [tech-debt/01](tech-debt/issues/01-public-stub-docstrings.md) выполнить
   [tech-debt/09](tech-debt/issues/09-build-generated-api-docs.md), затем
   [tech-debt/10](tech-debt/issues/10-write-user-docs-and-examples.md).
   Локальная docs build не добавлена в Blocked by для PyPI-релиза; публичная
   публикация сайта ожидает шага 7.
5. **Пройти общую приёмку 40 и ручную 46.** Полная автоматическая матрица на
   валидных fixtures; release baseline; desktop Excel без repair dialog,
   пересчёт Formula, refresh Pivot и fixture поведения insert_rows.
   Оформить решение/результат tech-debt/07. Каждый результат привязан к ревизии.
6. **Подготовить артефакты 41.** Добавить подтверждённый MIT notice, собрать
   wheel/sdist по матрице 45, проверить metadata/typing/README и чистую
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
итоговый трекер содержит 82 задачи.
Наличие тестов отмечено, но их успешный прогон этим аудитом не подтверждается.
Сборка, tests, benchmarks, desktop Excel и внешние PyPI/TestPyPI состояния не
проверялись. Соседний benchmark-репозиторий не читался; вывод об отсутствии
runner/результатов относится только к текущему репозиторию.

Изменена документация, код библиотеки и тестов не менялся. Проверены ссылки,
статусы, номера зависимостей, отсутствие циклов и соответствие карт issue-файлам.

Название коммита: `docs: reconcile feature tasks and first release blockers`.
