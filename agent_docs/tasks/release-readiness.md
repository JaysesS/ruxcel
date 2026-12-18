# Ruxcel 0.1.0 — что осталось до измерений и выпуска

Локальная проверка 2026-12-18 на ревизии библиотеки `cfb7bf1`. [Вопросы для сессии](benchmarks/grilling.md) ·
[Разбивка на задачи](benchmarks/grilling.md#разбивка-на-задачи) ·
[Каталог бенчмарков](../../benchmarks/README.md) · [Правила оптимизации](optimization/spec.md).

**Измерения отложены.** Сначала согласовать правила для [потокового чтения](excel-engine/issues/48-streaming-load-contract.md),
[Excel Table без тела](bug-fixes/issues/53-table-without-body.md) и выполнить недостающие проверки библиотеки.
Вопрос о [крупных ZIP](bug-fixes/issues/57-range-style-materialization.md) вынесен отдельно. Он не препятствует проверкам малых книг.

## Состояние трекера

Срез по отслеживаемым в Git задачам. Источники статуса и зависимостей —
`Status` и `Blocked by` в issue. Статус ready-for-agent допускает зависимости.
Количество закрытых задач не показывает процент готовности.

| Фича | resolved | ready-for-agent | ready-for-human | needs-info | Всего |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Benchmarks](benchmarks/map.md) | 0 | 7 | 0 | 3 | 10 |
| [Bug fixes](bug-fixes/map.md) | 103 | 0 | 0 | 2 | 105 |
| [Excel Engine](excel-engine/map.md) | 42 | 6 | 2 | 1 | 51 |
| [Optimization](optimization/map.md) | 2 | 8 | 0 | 2 | 12 |
| [Tech debt](tech-debt/map.md) | 25 | 0 | 0 | 0 | 25 |
| **Всего** | 172 | 21 | 2 | 8 | 203 |

## Что проверено на установленном пакете

Подробные сценарии, fixtures и пробелы в проверках перечислены в [матрице автоматической приёмки](excel-engine/acceptance-matrix.md).
Для каждого исправления исходный пример и состав целевых проверок приведены в Answer.

| Область | Проверки | Задачи bug-fixes |
| --- | --- | --- |
| Данные Table | Стабильность ссылок, атомарность, заголовки, сортировка, строка итогов и прямое оформление | [27](bug-fixes/issues/27-stable-excel-table-handles.md), [35](bug-fixes/issues/35-atomic-table-write.md), [39](bug-fixes/issues/39-table-spec-serialization.md), [47](bug-fixes/issues/47-edited-table-totals.md), [51](bug-fixes/issues/51-table-header-uniqueness.md), [52](bug-fixes/issues/52-add-table-commit.md), [54](bug-fixes/issues/54-apply-spec-totals-bounds.md), [60](bug-fixes/issues/60-protect-table-headers-totals.md), [64](bug-fixes/issues/64-preserve-table-column-formats.md), [72](bug-fixes/issues/72-deleted-table-relationships.md), [80](bug-fixes/issues/80-table-name-validation.md), [91](bug-fixes/issues/91-template-table-range.md), [92](bug-fixes/issues/92-template-table-protected-rows.md), [93](bug-fixes/issues/93-table-grouped-hyperlinks.md), [99](bug-fixes/issues/99-table-sort-state-shift.md), [105](bug-fixes/issues/105-table-source-xml-values.md) |
| Очередь и Template | Чтение при пересечении блоков, snapshot, повторение, перенос оформления и высоты, разреженная очистка, пропущенные значения | [28](bug-fixes/issues/28-overlapping-block-read-order.md), [29](bug-fixes/issues/29-template-pending-writes.md), [37](bug-fixes/issues/37-sparse-range-clear.md), [38](bug-fixes/issues/38-insert-source-style.md), [50](bug-fixes/issues/50-repeating-style-precedence.md), [58](bug-fixes/issues/58-repeating-row-heights.md), [68](bug-fixes/issues/68-template-missing-values.md), [75](bug-fixes/issues/75-fill-formula-cache.md) |
| Formula | Ссылки A1, имена таблиц и листов, пересечения с повторяемыми строками, shared и array groups, различие отсутствующего и пустого cache | [30](bug-fixes/issues/30-insert-row-reference-tokens.md), [31](bug-fixes/issues/31-open-edit-insert-dependent-sheets.md), [32](bug-fixes/issues/32-template-formula-range-intersection.md), [36](bug-fixes/issues/36-stream-empty-formula-cache.md), [41](bug-fixes/issues/41-formula-cache-writer.md), [56](bug-fixes/issues/56-shared-formula-relative-references.md), [77](bug-fixes/issues/77-edited-formula-recalculation.md), [79](bug-fixes/issues/79-formula-length-before-mutation.md), [81](bug-fixes/issues/81-formula-trailing-brace.md), [89](bug-fixes/issues/89-table-insert-formula-groups.md), [90](bug-fixes/issues/90-merge-formula-groups.md), [94](bug-fixes/issues/94-table-formula-groups.md), [97](bug-fixes/issues/97-template-formula-groups.md) |
| OOXML | Новый и пустой лист, связи и имена parts, защита источника Pivot, панели и их сдвиг, книги без styles, ссылки, общие строки и границы разреженных листов | [33](bug-fixes/issues/33-open-edit-add-worksheet.md), [44](bug-fixes/issues/44-self-closing-sheet-data.md), [45](bug-fixes/issues/45-pivot-source-after-rename.md), [46](bug-fixes/issues/46-absolute-package-targets.md), [48](bug-fixes/issues/48-edited-freeze-panes.md), [49](bug-fixes/issues/49-workbook-without-styles-part.md), [63](bug-fixes/issues/63-hyperlink-fragment-and-label.md), [65](bug-fixes/issues/65-shared-strings-reader.md), [66](bug-fixes/issues/66-insert-rows-pane-bounds.md), [67](bug-fixes/issues/67-sparse-worksheet-open.md), [70](bug-fixes/issues/70-internal-link-writer.md), [71](bug-fixes/issues/71-worksheet-cdata-values.md), [82](bug-fixes/issues/82-pivot-output-relationships.md), [83](bug-fixes/issues/83-relationship-attribute-namespace.md), [87](bug-fixes/issues/87-edited-sheet-dimension.md), [95](bug-fixes/issues/95-external-link-xml.md), [96](bug-fixes/issues/96-internal-link-origin.md), [98](bug-fixes/issues/98-pivot-structural-ranges.md), [100](bug-fixes/issues/100-hyperlink-relationship-target.md), [104](bug-fixes/issues/104-external-link-encoded-target.md) |
| Значения и Style | Пустой текст, Blank, специальные символы, DATETIME в полночь, оформление без значения, исходные свойства xf, NA и NaT, часовой пояс DataFrame и форматы дат при пакетной записи | [40](bug-fixes/issues/40-full-style-serialization.md), [42](bug-fixes/issues/42-empty-text-round-trip.md), [43](bug-fixes/issues/43-midnight-datetime.md), [55](bug-fixes/issues/55-spreadsheet-text-escapes.md), [61](bug-fixes/issues/61-preserve-source-xf-attributes.md), [62](bug-fixes/issues/62-nullable-semantic-values.md), [84](bug-fixes/issues/84-dataframe-timestamp-timezone.md), [86](bug-fixes/issues/86-batch-date-formats.md), [88](bug-fixes/issues/88-implicit-blank-style.md) |
| Публичные ошибки | Типы исключений, контекст, сохранность прежнего файла, границы целых параметров, точность чисел и предупреждения при открытии | [34](bug-fixes/issues/34-save-exceptions.md), [59](bug-fixes/issues/59-worksheet-integer-input-errors.md), [69](bug-fixes/issues/69-scalar-numeric-errors.md), [76](bug-fixes/issues/76-worksheet-address-error-context.md), [78](bug-fixes/issues/78-workbook-open-warnings.md), [85](bug-fixes/issues/85-external-connections-warning.md), [101](bug-fixes/issues/101-native-memoryview-formats.md), [102](bug-fixes/issues/102-python-mapping-inputs.md), [103](bug-fixes/issues/103-formula-cache-types.md) |
| Открытие и поток | Границы LoadLimits обычных книг и завершение итерации после close | [73](bug-fixes/issues/73-workbook-open-load-limits.md), [74](bug-fixes/issues/74-closed-batch-scanner.md) |

Для шести методов открытия Workbook проверены путь и байты, равенство пределу и отказ при превышении.
В потоке `scan_batches` пока нет четырёх ограничений, а при передаче пути исходные байты читаются целиком.
[Проверки E49](excel-engine/issues/49-enforce-streaming-limits.md) охватывают текущий контракт.
Вопросы [L1](benchmarks/grilling.md#l1) и [L2](benchmarks/grilling.md#l2) касаются выбора параметров и момента отказа.
Для `LoadLimits` лучше использовать именованные аргументы, пока не согласован
[вопрос Q5 о позиционных вызовах](excel-engine/issues/49-enforce-streaming-limits.md#q5-позиционные-аргументы-loadlimits).

[Файлы для desktop Excel](excel-engine/issues/46-desktop-excel-acceptance.md)
позволяют повторить построение отчёта, правки, подстановку в шаблон и вставки строк.
Для ручной проверки есть [чек-лист](excel-engine/desktop-excel-checklist.md).
[Локальные результаты E41](excel-engine/issues/41-prepare-pypi-release.md) относятся
к конкретной сборке и платформе.

Две формы записи значений из сторонних файлов требуют отдельного
[обсуждения L6](benchmarks/grilling.md#l6). В ячейке с `t="str"` без
формулы ведущие нули могут исчезать при обычном чтении. Буквальное
значение `false` в ячейке с `t="b"` читается как True, числовое `0`
читается как False.

Локальная сборка [документации и примеров](tech-debt/issues/10-write-user-docs-and-examples.md) проверяет пользовательские сценарии.
[Статические проверки](tech-debt/issues/25-local-static-checks.md) охватывают отдельные Rust crates.
В [26](tech-debt/issues/26-installed-test-types.md) дополнительно проверен строгий mypy для тестов установленного пакета.

### Источники аудита

Требования и сценарии перечислены в [спецификации Excel Engine](excel-engine/spec.md#матрица-scope-и-приёмки).
Сверять их с [публичным API](../../ruxcel.pyi) и [проверками установленного пакета](../../tests/e2e/installed/workbook.py).
Сведения о первоначальных позициях в коде сохранены в истории этого документа на `9195508`.

Проверка обычного открытия выполняется в [сервисе Workbook](../../src/application/workbook_service.rs)
и [адаптере OOXML](../../src/adapters/ooxml.rs) через `validate_load_limits`. Отдельный
[потоковый reader](../../src/adapters/ooxml/batch.rs) рассматривается в [49](excel-engine/issues/49-enforce-streaming-limits.md).
Для [гипотезы о повторных проходах](optimization/issues/02-xlsx-io-scan-and-compression.md)
относящиеся к листу функции адаптера — `read_links`, `read_layout` и `read_merges`.
Сохранение открытого пакета выполняет [патчер](../../src/adapters/patcher.rs).
Из структуры кода нельзя сделать вывод о времени работы.

## Последовательность работ

| Этап | Результат и условие перехода |
| --- | --- |
| 1. Код v1 | Определить поведение Table без строк данных [53](bug-fixes/issues/53-table-without-body.md), согласовать 48, выполнить 49. Приёмка кода [50](excel-engine/issues/50-code-acceptance.md) связывает весь обещанный scope с актуальными проверками |
| 2. Совместимость | Выполнить [46](excel-engine/issues/46-desktop-excel-acceptance.md) на Windows 11 и заполнить [checklist](excel-engine/desktop-excel-checklist.md). Завершить [34](excel-engine/issues/34-insert-rows-with-formula-updates.md) по эталонной вставке. При расхождении вернуться к коду |
| 3. Внутренние измерения | Только на проверенной ревизии выполнить [51](excel-engine/issues/51-release-baselines.md) для обязательных I1–I2 и дополнительного I3. Приложить результаты к [40](excel-engine/issues/40-public-limits-and-compatibility-verification.md). Задача 51 не зависит от закрытия 40 |
| 4. Сравнения | После 40 и решений [01](benchmarks/issues/01-write-benchmark-method.md) и [03](benchmarks/issues/03-pair-protocol.md) выполнить [04–08](benchmarks/map.md). После 40 и 01 отдельно измерить I4 в 09. Для I5 в 10 дополнительно требуется решение 02 |
| 5. Оптимизации | Разобрать измеренные части по [протоколу](optimization/spec.md). Подтвердить пользу на полном сценарии либо оставить код без изменений. После правок обновить результаты затронутых проверок и сравнений |

Строгий порядок с desktop Excel перед внутренними измерениями — рекомендуемый
план до обсуждения [P5](benchmarks/grilling.md#p5). Это исключает замеры
до завершения возможных исправлений вставки. Внутренние baseline в 40
предусмотрены [решением владельца 44](excel-engine/issues/44-production-release-gate.md#comments).
Сравнения и необязательные улучшения сами по себе не блокируют выпуск.

### Независимая ветка выпуска после 40

1. [41](excel-engine/issues/41-prepare-pypi-release.md) — проверить wheel для
   CPython 3.12–3.14 на Linux x86_64, macOS arm64 и Windows x86_64 по
   [45](excel-engine/issues/45-release-support-matrix.md#comments), sdist,
   чистую установку, MIT, typing и README. TestPyPI выполняет владелец.
2. [42](excel-engine/issues/42-publish-first-release-to-pypi.md) — публикация
   `ruxcel` 0.1.0 владельцем и независимая проверка установки. Известная
   воспроизводимая регрессия блокирует production. При изменении кода
   кандидата результаты старой ревизии не переносить автоматически.

## Границы аудита

Проверка кода `cfb7bf1` на Linux x86_64. На CPython 3.14.0
прошли `make lint` и `make test`. В четырёх Rust crates выполнено 60 тестов
(6, 29, 4, 21), без пропусков. Все семь проверок pytest прошли.
Они включают сборку, чистую установку wheel и sdist с extras, mypy и
pyright на корректных и некорректных вызовах и запуск полного
набора workbook на обеих установках. Отдельно через установленный
extension прошли 2 695 E2E без пропусков. Время `make test` составило
6 мин 24,215 с, отдельного E2E-прогона — 540,07 с. При отдельном E2E-прогоне шли
параллельные сборки. Успешный запуск `make test` выполнен отдельно.
По времени этих проверок нельзя оценить
производительность библиотеки.

Отдельно прошли `cargo fmt -- --check` и Clippy с `-D warnings` для
каждого crate, строгий mypy для тестов workbook и `make docs` в среде
с группой docs. Проверены пять примеров и 602 локальные ссылки.
Для E46 заново собраны 13 книг. Архивы сверены по SHA-256, CRC,
структуре XML и значениям ячеек в двух режимах openpyxl 3.1.5.
В E41 проверены пять чистых установок без extras на Linux
с Python 3.12.3 и 3.14.0.
Сборку для выпуска нужно получать из чистого снимка Git.
В локальный тестовый sdist из рабочего дерева вошли также
неотслеживаемые файлы дизайна.

Проверки XML и локальной установки не подтверждают поведение desktop Excel,
пересчёт формул, refresh Pivot и всю матрицу платформ. Бенчмарки и публикации
не проводились. Исходный аудит доступен в истории `9195508` и
[tech-debt/06](tech-debt/issues/06-review-first-release-readiness.md).
