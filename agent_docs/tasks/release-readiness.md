# Ruxcel 0.1.0 — что осталось до измерений и выпуска

Сверка 2026-12-17 по `6dfa5e9`. Последнее изменение библиотеки в этой ревизии —
`86bd7e5`. [Вопросы для сессии](benchmarks/grilling.md) ·
[Разбивка на задачи](benchmarks/grilling.md#разбивка-на-задачи) ·
[Каталог бенчмарков](../../benchmarks/README.md) ·
[Правила оптимизации](optimization/spec.md).

**Начать с [bug-fixes/27](bug-fixes/issues/27-stable-excel-table-handles.md).**
Проверить, что повторный `delete` не удаляет соседнюю Excel Table.
Следом проверить порядок отложенных изменений и snapshot Template.
Параллельно можно согласовать [лимиты streaming](excel-engine/issues/48-streaming-load-contract.md).
Новые замеры отложены до завершения работ по коду.

## Состояние трекера

Срез после регистрации задач аудита. Источники статуса и зависимостей —
`Status` и `Blocked by` в issue. Статус ready-for-agent допускает зависимости.
Количество закрытых задач не показывает процент готовности.

| Фича | resolved | ready-for-agent | ready-for-human | needs-info | Всего |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Excel Engine](excel-engine/map.md) | 42 | 6 | 2 | 1 | 51 |
| [Bug fixes](bug-fixes/map.md) | 26 | 12 | 0 | 0 | 38 |
| [Benchmarks](benchmarks/map.md) | 0 | 7 | 0 | 3 | 10 |
| [Optimization](optimization/map.md) | 2 | 8 | 0 | 2 | 12 |
| [Tech debt](tech-debt/map.md) | 22 | 1 | 0 | 0 | 23 |
| **Всего** | **92** | **34** | **2** | **6** | **134** |

## Что изменилось с сентябрьского аудита

- В [публичном API](../../ruxcel.pyi) и [e2e](../../tests/e2e/installed/workbook.py)
  есть прямые Style, Formula с cache, Link, Range, Table, Pivot, Template,
  batch-операции и streaming. Закрыты прежние 26 исправлений. Новые задачи
  проверяют другие комбинации операций и граничные условия.
- Выделены [domain](../../src/domain/mod.rs), [application](../../src/application/mod.rs)
  и [adapters](../../src/adapters/mod.rs). Завершена
  [работа над независимой IR](tech-debt/issues/07-workbook-domain-boundary.md).
  [Общий запуск](../../Makefile) охватывает четыре Rust crates и Python.
- Публичные сигнатуры, MIT и матрица релиза определены. Есть
  [API Reference](tech-debt/issues/09-build-generated-api-docs.md), остаются
  [руководства и исполнимые примеры](tech-debt/issues/10-write-user-docs-and-examples.md).
  Публикация сайта ждёт PyPI, локальная документация не блокирует приёмку.
- Есть [вставка строк](optimization/issues/04-measure-repeated-row-insertion.md)
  и [рендер блоков](optimization/issues/05-measure-repeating-template-blocks.md)
  с историческими внутренними измерениями. В текущем репозитории нет
  сравнительного runner и обязательных результатов streaming/materialization.

## Риски контракта

Проверки domain выполнены на исходниках этой ревизии. Для статических находок
сначала нужен минимальный тест на новом wheel. Если риск не подтвердится,
зафиксировать полученный результат. Не исправлять предположение без проверки.

| Приоритет проверки | Наблюдение | Доказательство и задача |
| --- | --- | --- |
| Сохранность данных | После удаления одной Table старая ссылка по индексу может удалить соседнюю. Отказ записи с заголовком или сортировкой может оставить данные | Статика [27](bug-fixes/issues/27-stable-excel-table-handles.md), [35](bug-fixes/issues/35-atomic-table-write.md) |
| Наблюдаемое состояние | При пересечении блоков порядок чтения может изменить итог B1. В render могут исчезнуть отложенные записи и Style | Статика [28](bug-fixes/issues/28-overlapping-block-read-order.md), [29](bug-fixes/issues/29-template-pending-writes.md) |
| Formula и вставка | `Items[Q2]` превращается в `Items[Q3]`. Внутренние ссылки с Unicode и сочетание Table + A1 отвергаются. Возможен адрес за последней строкой | Воспроизведено в [shift_rows, 30](bug-fixes/issues/30-insert-row-reference-tokens.md) |
| Template | Диапазон `Data!A1:A7` не распознаётся как ссылка на блок Data в строках 3–5 | Воспроизведено в [references_rows, 32](bug-fixes/issues/32-template-formula-range-intersection.md) |
| Открытый XLSX | Возможны расхождение Formula другого листа с XML, неверный сдвиг исходного Style и ошибка при сохранении нового Worksheet | Статика [31](bug-fixes/issues/31-open-edit-insert-dependent-sheets.md), [38](bug-fixes/issues/38-insert-source-style.md), [33](bug-fixes/issues/33-open-edit-add-worksheet.md) |
| Публичные ошибки | `save` и `to_bytes` преобразуют ошибки в `RuntimeError`. Это повторено в stub и расходится со спецификацией | Статика [34](bug-fixes/issues/34-save-exceptions.md) |
| Streaming | Пустой cache теряется при выдаче BatchCell. Пути scan не передают LoadLimits, весь файл по path сначала читается в память | Статика [36](bug-fixes/issues/36-stream-empty-formula-cache.md), [48](excel-engine/issues/48-streaming-load-contract.md), [49](excel-engine/issues/49-enforce-streaming-limits.md) |
| Большие диапазоны | `Range.clear` дважды обходит прямоугольник и запоминает каждую пустую позицию. Лимит fill здесь не применяется | Статика [37](bug-fixes/issues/37-sparse-range-clear.md) |

Дополнительно проверить перед W1 пустую строку и Blank после round-trip.
[Текущий тест](../../tests/e2e/installed/workbook.py#L139) проверяет их
в памяти. [Reader](../../src/adapters/ooxml.rs#L2160) относит полночь к Date.
На малом fixture сопоставить форматы и типы до выводов по mixed.
[Проверки ZIP/XML](../../tests/e2e/installed/workbook.py#L21) уже вызываются
для Tables, Pivot и render. [Синтетический Pivot](../../tests/e2e/installed/workbook.py#L527)
не подтверждает refresh в реальном Excel.

### Источники аудита

Ссылки на строки относятся к `6dfa5e9`. Для проверки на следующей ревизии
ориентироваться на публичный сценарий из задачи.

| Задачи bug-fixes, если не указано иное | Проверенные участки и примеры |
| --- | --- |
| 27 | [доступ к таблице](../../src/lib.rs#L1015), [удаление](../../src/lib.rs#L1216), [контракт](../../ruxcel.pyi#L573) |
| 28 | [fill](../../src/lib.rs#L4362), [очередь стилей](../../src/lib.rs#L4463), [чтение C1](../../src/lib.rs#L4169), [проверка](../../tests/e2e/installed/workbook.py#L2309) |
| 29 | [compile копирует сессию](../../src/lib.rs#L1271), [скалярный вариант](../../tests/e2e/installed/workbook.py#L1147) |
| 30 | [shift_rows](../../src/domain/formulas.rs#L52) |
| 31, 38 | [Domain](../../src/domain/operations.rs#L411), [reader](../../src/adapters/ooxml.rs#L2258), [Patcher](../../src/adapters/patcher.rs#L202) |
| 32 | [references_rows](../../src/domain/formulas.rs#L4), [Render](../../src/application/template_service.rs#L114) |
| 33 | [добавление](../../src/application/workbook_service.rs#L92), [patcher](../../src/adapters/patcher.rs#L102), [все имена в исходном ZIP](../../src/adapters/ooxml.rs#L961) |
| 34 | [save и to_bytes](../../src/lib.rs#L687), [Docstrings](../../ruxcel.pyi#L685) |
| 35 | [запись matrix](../../src/lib.rs#L3426) |
| 36 | [xml_batch_cell](../../src/adapters/ooxml/batch.rs#L339), [BatchCell.has_cached_value](../../src/lib.rs#L1605), [stub](../../ruxcel.pyi#L212) |
| 37 | [clear_range](../../src/domain/operations.rs#L211), [Range.clear](../../src/lib.rs#L4407) |
| Engine 48–49 | [scan_batches](../../ruxcel.pyi#L268), [загрузка источника](../../src/application/workbook_service.rs#L320), [поток](../../src/adapters/ooxml/batch.rs#L52), [проверка ZIP/XML](../../src/adapters/ooxml.rs#L890) |
| Optimization 01, 02 | [scalar write](../../src/lib.rs#L4122), [открытие книги](../../src/adapters/ooxml.rs#L2133), [карта измерений](optimization/spec.md#карта-измерений-и-гипотез) |

## Последовательность работ

| Этап | Результат и условие перехода |
| --- | --- |
| 1. Код v1 | Проверить и закрыть [27–38](bug-fixes/map.md), согласовать 48, выполнить 49. Приёмка кода [50](excel-engine/issues/50-code-acceptance.md) связывает весь обещанный scope с актуальными проверками |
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

Проверены пять спецификаций и карт, статусы и зависимости локального трекера,
ADR, ключевые пути Rust и PyO3, stubs, покрытие installed e2e и существующие
скрипты. `rustc 1.88.0` с `--edition=2021 --test` дал 17/17 в domain и
2/2 в application с локально собранным domain. Два дополнительных набора
проверок Formula описаны в задачах 30 и 32. Это не сквозной прогон Python.

Локально установленное расширение не содержит `Workbook.open_template_bytes`
из текущего кода, поэтому не использовалось для подтверждения поведения
новой версии. Сборка wheel/sdist, полный `make test`, `make lint`,
desktop Excel, бенчмарки и внешние публикации не выполнялись.
Соседние репозитории не проверялись. Предыдущий аудит доступен в истории
`6dfa5e9` и [tech-debt/06](tech-debt/issues/06-review-first-release-readiness.md).
