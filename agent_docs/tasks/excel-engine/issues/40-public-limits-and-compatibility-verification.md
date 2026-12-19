# 40: Публичные границы и compatibility verification

Type: task
Status: resolved
Blocked by: tech-debt/07, 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 29, 30, 32, 33, 34, 35, 38, 50, 51

## What to build

Пользователь получает безопасные границы загрузки, единые диагностические ошибки и подтверждённую совместимость созданных и отредактированных XLSX.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Testing Decisions, matrix scope и [глоссарий Ruxcel](../../../CONTEXT.md). `LoadLimits` нельзя полностью отключить; главный test seam — публичный Python API с bytes round-trip и независимой ZIP/XML-проверкой.

## Acceptance criteria

- [x] Превышение LoadLimits и неверные публичные входы дают TypeError, ValueError или OSError с контекстом операции.
- [x] Regression fixtures, ZIP/XML validation и desktop Excel checklist покрывают согласованный scope.

## Предыдущая реализация

`LoadLimits` выполняет предзагрузочную проверку ZIP/XML для всех Workbook open
API; e2e проверяет package relationships и content types, а ручной checklist
находится в `desktop-excel-checklist.md`.

## Аудит 2026-09-11

Checklist не содержит результатов. ZIP/XML test проверяет plain-text книгу, Pivot fixture неполон; save/to_bytes возвращают RuntimeError (src/lib.rs:530), вопреки TypeError/ValueError/OSError из spec. Baseline streaming/materialization не зафиксирован.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Остаток приёмки

- [x] Все виды LoadLimits проверены на open_read/open_edit/scan и новых
  open_template путях; лимиты нельзя отключить, ошибки не вызывают panic.
- [x] Ошибки save/to_bytes соответствуют TypeError/ValueError/OSError с
  контекстом операции; неподдержанные публичные входы валидируются до mutation.
- [x] Независимая ZIP/XML проверка покрывает валидные Table/Pivot/style/layout/
  Formula/Template fixtures в create/edit/render, включая no-op и повторный save.
- [x] Записаны воспроизводимые baseline времени/peak memory materialization
  и peak memory/latency первой строки streaming: код, fixture, команды,
  версии, повторные raw measurements; числовой порог до замеров не придумывается.
- По решению владельца от 2026-12-19 ручной прогон и запись его результатов
  остаются в [46](46-desktop-excel-acceptance.md#answer). До получения протокола
  явно указывать, что совместимость в Excel не проверена.
- [x] Проверено решение tech-debt/07, полная поддержка из spec подтверждена
  таблицей «сценарий → проверка → результат».

Известные дефекты исправляются в указанных bug-задачах; эта задача отвечает
за оставшуюся общую защиту и совокупную приёмку, не заменяя их вторым списком fixes.

## Порядок приёмки на 2026-12-17

Прежние вопросы 44, 45, 47 и bug-fixes/17 закрыты. Сентябрьский аудит выше
исторический. Сегодня ZIP/XML также проверяется для Tables, Pivot и Template.
Остаются полная матрица и доказательства на одной ревизии.

1. [48](48-streaming-load-contract.md) и [49](49-enforce-streaming-limits.md)
   закрывают лимиты, [bug-fixes/34](../../bug-fixes/issues/34-save-exceptions.md)
   исправляет ошибки сохранения.
2. [50](50-code-acceptance.md) собирает автоматическую матрицу после
   исправлений. [46](46-desktop-excel-acceptance.md) и
   [34](34-insert-rows-with-formula-updates.md) завершают ручную и структурную проверку.
3. [51](51-release-baselines.md) даёт внутренние baseline. После проверки
   всех результатов закрыть 40. Публичные сравнения и optional оптимизации
   не входят в условия её закрытия.

## Comments

2026-12-18 · [P5](../../benchmarks/grilling.md#p5) подтверждает порядок
E50 → E46 → E34 → E51 → E40. На одной принятой ревизии нужны результаты
автоматических проверок, ручной сверки в Excel, вставки и внутренних I1 и I2.
Так измерения учитывают возможные правки по итогам ручной проверки.
После E40 подготовка выпуска и парные сравнения идут независимо.

2026-12-19 · Владелец отложил E46 и разрешил идти дальше. Для текущей
работы действует порядок E50 → E34 → E51 → E40. При исправлениях после
сверки с Excel повторить затронутую приёмку и измерения.

## Answer

2026-12-19 · В соответствии с решением владельца принята автоматическая
часть на Linux x86_64, CPython 3.14.0, сборка `4f8a69497911` поверх
`e92abdc`. [Ручная проверка Excel](46-desktop-excel-acceptance.md#answer)
отложена. Совместимость с desktop Excel и включение ZIP64 не подтверждены.
Действует атомарный отказ L4. При выявлении отклонений повторить после
исправлений соответствующие проверки и замеры.

| Область | Проверки и результат |
|---|---|
| Публичные контракты | [Матрица 34 сценариев](../acceptance-matrix.md) содержит 93 различных имени проверок, найденных в исходниках. Все сценарии прошли. В [E50](50-code-acceptance.md#answer) зафиксированы 62 Rust-теста, установки из wheel и sdist, 7 внешних проверок, lint, типы и документация. Код и release wheel совпадают с E50. |
| LoadLimits | `open_load_limits` для read/edit/template и `scan_inclusive_limits` для потока прошли на path и bytes. Четыре включительные границы, фактическое распакованное содержимое, metadata, поздние отказы, ранее выданные порции и закрытие проверены в [E49](49-enforce-streaming-limits.md#answer). |
| Диагностика, атомарность | Неверные типы, имена, адреса, значения и формы матриц отклоняются до видимой мутации. Ошибки записи, замены и границ ZIP проверены среди прочего в `workbook_save_preserves_target_on_write_failure`, `workbook_save_cleans_up_after_failed_replacement` и `zip_directory_overflow_preserves_workbook_and_target`. |
| OOXML | В `desktop_sales_report` и [связанных проверках](../acceptance-matrix.md#входы-для-desktop-excel) сверены Table, Pivot, стили, layout, формулы, шаблоны, связи, no-op и повторное сохранение. [E34](34-insert-rows-with-formula-updates.md#answer) добавляет четыре случая Table. |
| Измерения | [I1–I3](51-release-baselines.md#answer), 240 успешных процессов, включая 40 прогревов. Время, peak RSS, первая строка и полный поток зафиксированы отдельно. |
| Архитектура | Подтверждена [T07](../../tech-debt/issues/07-workbook-domain-boundary.md#answer). В дереве зависимостей application → domain → unicase нет PyO3 и конкретных IO-библиотек. В исходниках обоих слоёв отсутствуют импорты файловой системы и OOXML-адаптеров. |

Повторная проверка установленного wheel после E34 дала 2 892 passed за
23,19 с без пропусков. Отдельно пройдена проверка Rust для сценария 20.
Прерванный ранее повтор сборки при передаче работы не учитывался.

```bash
mkdir -p target/e40/direct
TMPDIR="$PWD/target/e40/direct" target/ruxcel-check/bin/python -m pytest -q tests/e2e/installed/*.py --tb=short -rs
cargo tree --manifest-path src/application/Cargo.toml --locked --offline
cargo test --manifest-path src/domain/Cargo.toml --locked --offline keeps_blanks_last_with_descending_keys
```
