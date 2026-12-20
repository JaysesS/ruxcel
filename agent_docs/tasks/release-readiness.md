# Ruxcel · состояние перед первым выпуском 0.0.1

20 декабря 2026 года · [Технический отчёт](preflight-0.0.1.md) ·
[Журнал](preflight-log.md) · [Чек-лист владельца](owner-checklist.md)

**Публикация заблокирована.** Проверен чистый снимок 1adccb8 версии
0.1.0. Для 0.0.1 нужны утверждение владельца и другая сборка.
Локально пройдены [34 сценария](excel-engine/acceptance-matrix.md),
87 Rust-тестов и по 2 984 E2E в шести чистых установках
[wheel и sdist](excel-engine/linux-artifacts.md) на Linux x86_64.
Проверены [сайт и примеры](tech-debt/docs-site/verification.md#pre001).
Доступны [результаты W1, фиксированных режимов и I1–I7](../../benchmarks/results/pre001.md)
и [интерактивное сравнение](../../benchmarks/results/pre001/infographic.html).

Нужны [проверка в Excel](excel-engine/desktop-excel-checklist.md),
Windows x86_64 и macOS arm64, подтверждение внешнего отображения README,
проверка Actions на GitHub, смена версии и TestPyPI. Публикация пакета,
тег, GitHub Release и Pages выполняются только владельцем.

---

## История до текущей приёмки

Ниже сохранены прежние результаты и решения по рабочей версии 0.1.0.
Актуальный порядок действий приведён в начале документа.

## Ruxcel 0.1.0 — результаты проверок и готовность к выпуску

19 декабря 2026 года · рабочая сборка `1d9d61c0e708` в `1d26dbd` · [Итог сессии](grilling-report.md) · [Решения](benchmarks/grilling.md) ·
[Разбивка на задачи](benchmarks/grilling.md#разбивка-на-задачи) ·
[Каталог бенчмарков](../../benchmarks/README.md) · [Правила оптимизации](optimization/spec.md).

**Выпуск пока не готов.** Для 1d26dbd отдельно проверены
[Linux-сборка и установленные пакеты](performance-research.md#что-проверено-на-итоговой-сборке).
По 2 915 E2E для wheel и sdist, 83 Rust-теста, проверки типов,
шесть установок на CPython 3.12–3.14 и [новая W1](../../benchmarks/results/p19-w1.md).
Время и размер ниже во всех 16 сравнениях, пик выше в 14. [O17](optimization/issues/17-dense-storage.md)
остаётся экспериментом вне пакета. Для выпуска сохраняются проверки
чистой ревизии, остальных платформ и действия владельца.

**История автоматической приёмки до 1d26dbd.**
Закрыты E49, E52, B53, B106–B109 и [E50](excel-engine/issues/50-code-acceptance.md#answer).
19 декабря владелец отложил ручную приёмку и разрешил продолжать без
ожидания Windows. Это изменение порядка работ, совместимость с Excel
остаётся непроверенной.

[Единый отчёт](ruxcel-0.1.0-report.md) · [Итоговое сравнение W1](../../benchmarks/results/w1-final.md) · [Изменения метрик](../../benchmarks/results/w1-changes.md).

## Точка продолжения

1. Для 1d26dbd см. [состояние исследований и ограничения](performance-research.md).
   На предыдущих сборках пройдены [E34](excel-engine/issues/34-insert-rows-with-formula-updates.md#answer),
   [E51](excel-engine/issues/51-release-baselines.md#answer) и
   [E40](excel-engine/issues/40-public-limits-and-compatibility-verification.md#answer).
   Завершён [малый контроль W1](benchmarks/issues/04-runner-and-validation.md#answer).
   Завершены [пилоты openpyxl](benchmarks/issues/05-openpyxl-write.md#answer),
   [пилоты XlsxWriter](benchmarks/issues/06-xlsxwriter-write.md#answer),
   [I4](benchmarks/issues/09-scalar-baseline.md#answer) и начальные замеры I6–I7.
   Завершена [исходная сводка W1](benchmarks/issues/08-write-report.md#answer).
   Пройдены [I5](benchmarks/issues/10-multisheet-baseline.md#answer)
   и [O09](optimization/issues/09-review-measured-paths.md#answer).
   Завершены [изолированные испытания](optimization/experiments.md).
   Собран совместный вариант `73d0f95c9654`, [E41](excel-engine/issues/41-prepare-pypi-release.md#answer)
   проверена для Linux. Пройдены совместные [I1–I7, O09, O13, O14](../../benchmarks/results/internal-changes.md).
   Итоговый W1 прошёл обе пары, 32 прогрева и 160 измерений. Для выпуска
   требуются чистая ревизия, недостающие платформы и действия владельца по E41–E42.
   Исходная сборка та же, что в E50. Большие проверки повторять только для затронутых путей.
2. Приёмка E46 отложена владельцем. Существующие [промпт](excel-engine/windows-excel-prompt.md)
   и комплект `target/Ruxcel-0.1.0-Windows-E46-4f8a69497911.zip`
   относятся к исходной сборке. Перед приёмкой итоговой версии нужно
   обновить образцы, хеши и идентификатор кандидата.
   [В E46](excel-engine/issues/46-desktop-excel-acceptance.md#answer) записаны
   хеши, границы автоматической проверки и состав двух проходов.
3. По получении первого архива проверить эталонные вставки и собрать
   три `native-*.xlsx` из [исходника Excel](excel-engine/desktop-excel-checklist.md#контроль-с-исходной-сводной-таблицей-excel).
   Передать их для второго прохода. По расхождениям открыть bug-fixes,
   повторить затронутые тесты и замеры после исправлений. Включение ZIP64
   остаётся [условным](excel-engine/issues/53-conditional-zip64-output.md).

[Серия I1–I3](../../benchmarks/results/e51-4f8a6949-v1/summary.md) прошла полностью, 40 прогревов и 200 измерений. В [первой сводке W1](../../benchmarks/results/w1-baseline.md) есть все 16 строк,
32 прогрева и 160 корректных измерений. Каждая пара измеряла Ruxcel заново.
У openpyxl и Ruxcel время зависит от профиля и размера. На этих восьми
входах медиана времени XlsxWriter меньше медианы Ruxcel. Показатели
относятся к исходной сборке. Изменения, проверка их эффекта и рекомендации
по режиму чтения приведены в [трекере оптимизаций](optimization/map.md).

В предыдущей [совместной сборке 73d0f95c9654](../../benchmarks/results/w1-final.md) медиана
времени записи Ruxcel меньше на всех восьми входах с openpyxl и на
шести с XlsxWriter. На смешанных данных XlsxWriter быстрее. Пик Ruxcel
остаётся выше у обеих пар. В I5 при согласованном росте XLSX на 1,6–2,5%
время сохранения уменьшилось на 18,4–40,7%. В I2 у numbers с metadata
и порцией 1 задержка до первой строки выросла. Ограничения перечислены
в [отчёте](ruxcel-0.1.0-report.md).

## Состояние трекера

Срез по пяти основным картам с учётом [T29](tech-debt/issues/29-local-git-files.md#answer) и [O17](optimization/issues/17-dense-storage.md#answer). У всех 222 задач
есть ссылки в картах. Циклов, отсутствующих зависимостей и закрытых задач
с открытыми зависимостями не обнаружено. Включена [T24](tech-debt/issues/24-docs-site-design.md).
Её [отдельный трекер сайта](tech-debt/docs-site/map.md) ведёт собственную
нумерацию и в эту таблицу не входит.
Источники статуса и зависимостей —
`Status` и `Blocked by` в issue. Статус ready-for-agent допускает зависимости.
Количество закрытых задач не показывает процент готовности.

| Фича | resolved | claimed | ready-for-agent | ready-for-human | Всего |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Benchmarks](benchmarks/map.md) | 10 | 0 | 0 | 1 | 11 |
| [Bug fixes](bug-fixes/map.md) | 112 | 0 | 0 | 0 | 112 |
| [Excel Engine](excel-engine/map.md) | 49 | 0 | 1 | 3 | 53 |
| [Optimization](optimization/map.md) | 17 | 0 | 0 | 0 | 17 |
| [Tech debt](tech-debt/map.md) | 29 | 0 | 0 | 0 | 29 |
| **Всего** | 217 | 0 | 1 | 4 | 222 |

## Что проверено на установленном пакете

**Совместная сборка 73d0f95c9654.** Включены выбранный владельцем
[перенос Deflate](optimization/issues/02-xlsx-io-scan-and-compression.md#answer)
и исправления [B111](bug-fixes/issues/111-template-overwritten-sorted-formula.md#answer)
и [B112](bug-fixes/issues/112-deflate-interrupted-read.md#answer).
Проверены 83 теста Rust, 63 проверки runner и упаковки, 2 913 E2E
на каждом из двух установленных пакетов CPython 3.14, 43 файла mypy,
Pyright, `make lint`, пять примеров и строгая сборка документации.
Шесть чистых установок и набор SHA-256 приведены в [E41](excel-engine/issues/41-prepare-pypi-release.md#кандидат-73d0f95c9654-от-19-декабря-2026-года).

### Состояние до оптимизаций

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

### Реализация согласованных контрактов

- **L1, L2, L5.** [E49](excel-engine/issues/49-enforce-streaming-limits.md#answer)
  добавляет именованный `load_limits` в `scan_batches`. Проверены path и bytes,
  шесть входов Workbook, оба режима metadata, ранние и поздние ошибки.
  Сервис ограничивает чтение пути. [Общий код адаптеров](../../src/adapters/ooxml/load.rs)
  проверяет размеры и коэффициенты ZIP, фактическую распаковку и глубину XML.
  При позднем отказе полные выданные порции доступны, частичная не выдаётся.
  В сборке E50 поток не строит Workbook IR, но держит исходный архив в памяти.
  В совместной сборке [O12](optimization/map.md) читает путь через открытый дескриптор.
  Стандартные лимиты прежние. Конструктор `LoadLimits` принимает позиционные,
  именованные и смешанные аргументы в runtime и stub.
- **L3 и L3.1.** В [B53](bug-fixes/issues/53-table-without-body.md#answer)
  проверка числа строк данных перенесена в модель Table. Создание или
  сужение до нуля строк атомарно отклоняется. Строка Blank допустима.
  Для исходных пустых таблиц проверены разрешённые изменения, сохранность
  итогов, соседних ячеек и связей Pivot.
- **L4.** В [E52](excel-engine/issues/52-zip64-compatibility.md#answer)
  выявлено неявное включение ZIP64 при переполнении каталога. В
  [B108](bug-fixes/issues/108-classic-zip-output.md#answer) добавлен
  [контроль записи](../../src/adapters/classic_zip.rs) для writer, повторной
  упаковки и patcher. При превышении границы классического ZIP операция
  возвращает `OSError`. Прежний файл и логическое состояние книги сохранены.
  Совместимость с Excel и работа на многогигабайтных файлах не подтверждены.
- **L6.1–L6.8.** [B106](bug-fixes/issues/106-source-str-without-formula.md#answer)
  сохраняет исходный TEXT, включая ведущие нули и пустую строку. Отсутствие
  значения даёт Blank. [B107](bug-fixes/issues/107-source-boolean-values.md#answer)
  согласует логические значения и кеши формул в read, edit, render и scan.
  В [B109](bug-fixes/issues/109-scan-values-before-start-row.md#answer)
  исправлен разбор индексов общих строк перед началом выборки. Учитываются
  якоря shared formulas, глубина XML проверяется и в пропущенных элементах.

Локальная сборка [документации и примеров](tech-debt/issues/10-write-user-docs-and-examples.md) проверяет пользовательские сценарии.
[Статические проверки](tech-debt/issues/25-local-static-checks.md) охватывают отдельные Rust crates.
В [26](tech-debt/issues/26-installed-test-types.md) дополнительно проверен строгий mypy для тестов установленного пакета.

### Источники аудита

Требования и сценарии перечислены в [спецификации Excel Engine](excel-engine/spec.md#матрица-scope-и-приёмки).
Сверять их с [публичным API](../../ruxcel.pyi) и [проверками установленного пакета](../../tests/e2e/installed/).
Сведения о первоначальных позициях в коде сохранены в истории этого документа на `9195508`.

Проверка обычного открытия выполняется в [сервисе Workbook](../../src/application/workbook_service.rs)
и [адаптере OOXML](../../src/adapters/ooxml.rs) через `validate_load_limits`. Отдельный
[потоковый reader](../../src/adapters/ooxml/batch.rs) проверен в [49](excel-engine/issues/49-enforce-streaming-limits.md#answer).
Для [гипотезы о повторных проходах](optimization/issues/02-xlsx-io-scan-and-compression.md)
относящиеся к листу функции адаптера — `read_links`, `read_layout` и `read_merges`.
Сохранение открытого пакета выполняет [патчер](../../src/adapters/patcher.rs).
Из структуры кода нельзя сделать вывод о времени работы.

## Последовательность работ

| Этап | Результат и условие перехода |
| --- | --- |
| 1. Код v1 | Пройдено. После E49, E52, B53 и B106–B109 выполнена [E50](excel-engine/issues/50-code-acceptance.md#answer) |
| 2. Вставки | [34](excel-engine/issues/34-insert-rows-with-formula-updates.md#answer) пройдена, 436 проверок. Эталоны Windows 11 остаются в [46](excel-engine/issues/46-desktop-excel-acceptance.md) |
| 3. Внутренние измерения | [51](excel-engine/issues/51-release-baselines.md#answer) и [40](excel-engine/issues/40-public-limits-and-compatibility-verification.md#answer) пройдены. Проверено 2 892 E2E без пропусков. |
| 4. Сравнения | [04–06 и 08–10](benchmarks/map.md) пройдены. Включены оба размера W1, отдельно сохранены пилоты, проверки и внутренние замеры |
| 5. Оптимизации | [O09](optimization/issues/09-review-measured-paths.md#answer) пройдена. [Журнал](optimization/experiments.md) содержит результаты изолированных проверок. Совместная проверка и итоговые замеры завершены |

После решения от 2026-12-19 порядок из [P5 от 2026-12-18](benchmarks/grilling.md#p5)
изменён только в части ожидания E46. Внутренние baseline в 40
предусмотрены [решением владельца 44](excel-engine/issues/44-production-release-gate.md#comments).
Сравнения и необязательные улучшения сами по себе не блокируют выпуск.

**Приоритет владельца от 2026-12-18 — XLSX от 4 ГБ.** После E40 проверены
оптимизации [чтения](optimization/issues/13-large-xlsx-read-memory.md)
и [сохранения](optimization/issues/14-large-xlsx-write-memory.md) на меньших книгах.
В самом конце только по отдельному запросу владельца возможна разовая
локальная [проверка I8](benchmarks/issues/11-large-xlsx-4gb.md)
с [отдельным бюджетом](benchmarks/grilling.md#m12). До запроса не создавать
экстремальные входы и не запускать I8. Это не условие выпуска.
[Выбор режима](../../docs/guides/read.md) описан в измеренных границах.
Поддержка объёмов 4 и 8 ГБ не подтверждена.

### Независимая ветка выпуска после 40

1. [41](excel-engine/issues/41-prepare-pypi-release.md) — проверить wheel для
   CPython 3.12–3.14 на Linux x86_64, macOS arm64 и Windows x86_64 по
   [45](excel-engine/issues/45-release-support-matrix.md#comments), sdist,
   чистую установку, MIT, typing и README. По [P5.1](benchmarks/grilling.md#p51)
   собрать sdist из чистого Git-снимка без `agent_docs/` и `benchmarks/`,
   сверить состав, включая тесты, и установку. TestPyPI выполняет владелец.
2. [42](excel-engine/issues/42-publish-first-release-to-pypi.md) — публикация
   `ruxcel` 0.1.0 владельцем и независимая проверка установки. Известная
   воспроизводимая регрессия блокирует production. При изменении кода
   кандидата результаты старой ревизии не переносить автоматически.

## Границы аудита

### Исходная проверка до оптимизаций

[Проверка E50](excel-engine/issues/50-code-acceptance.md#answer)
относится к незакоммиченным исходникам с манифестом `4f8a69497911` на
Linux x86_64 с CPython 3.14.0. Сверены 34 сценария. Пройдены `make lint`,
проверки новых файлов, fmt и Clippy с запретом предупреждений во всех четырёх
crates, строгий mypy, публичные docstrings, пять примеров и MkDocs в строгом
режиме. `make test` дал 62 Rust-теста и 7 внешних проверок pytest. Они
включают установку wheel и sdist с extras, E2E, mypy и Pyright в каждой
среде. Отдельно прошли 2 888 E2E без пропусков. У 23 книг для E46
проверены CRC, 311 XML-частей, связи, открытие через path и bytes, значения
и формулы в двух режимах openpyxl 3.1.5. В документации проверены
2 170 относительных ссылок из Markdown и 609 ссылок с девяти страниц
локальной сборки. Битых ссылок не обнаружено.

У исходной сборки в тестовый sdist попадали внутренние документы и
benchmarks. В [предварительной сборке E41](excel-engine/issues/41-prepare-pypi-release.md#answer)
состав исправлен и проверен на трёх версиях CPython для Linux.
Остаётся проверка чистой ревизии по P5.1. Публикаций не было.

### История предыдущей проверки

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
При прошлой локальной проверке в тестовый sdist из рабочего дерева вошли
также неотслеживаемые тогда файлы дизайна. После `e92abdc` они входят
в Git. В E41 проверить явное исключение `agent_docs/` и `benchmarks/`.

Проверки XML и локальной установки не подтверждают поведение desktop Excel,
пересчёт формул, refresh Pivot и всю матрицу платформ. Бенчмарки и публикации
не проводились. Исходный аудит доступен в истории `9195508` и
[tech-debt/06](tech-debt/issues/06-review-first-release-readiness.md).
