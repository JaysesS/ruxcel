# 40: Публичные границы и compatibility verification

Type: task
Status: ready-for-agent
Blocked by: tech-debt/07, 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 29, 30, 32, 33, 34, 35, 38, 46, 50, 51

## What to build

Пользователь получает безопасные границы загрузки, единые диагностические ошибки и подтверждённую совместимость созданных и отредактированных XLSX.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), Testing Decisions, matrix scope и [глоссарий Ruxcel](../../../CONTEXT.md). `LoadLimits` нельзя полностью отключить; главный test seam — публичный Python API с bytes round-trip и независимой ZIP/XML-проверкой.

## Acceptance criteria

- [ ] Превышение LoadLimits и неверные публичные входы дают TypeError, ValueError или OSError с контекстом операции.
- [ ] Regression fixtures, ZIP/XML validation и desktop Excel checklist покрывают согласованный scope.

## Предыдущая реализация

`LoadLimits` выполняет предзагрузочную проверку ZIP/XML для всех Workbook open
API; e2e проверяет package relationships и content types, а ручной checklist
находится в `desktop-excel-checklist.md`.

## Аудит 2026-09-11

Checklist не содержит результатов. ZIP/XML test проверяет plain-text книгу, Pivot fixture неполон; save/to_bytes возвращают RuntimeError (src/lib.rs:530), вопреки TypeError/ValueError/OSError из spec. Baseline streaming/materialization не зафиксирован.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Остаток приёмки

- [ ] Все виды LoadLimits проверены на open_read/open_edit/scan и новых
  open_template путях; лимиты нельзя отключить, ошибки не вызывают panic.
- [ ] Ошибки save/to_bytes соответствуют TypeError/ValueError/OSError с
  контекстом операции; неподдержанные публичные входы валидируются до mutation.
- [ ] Независимая ZIP/XML проверка покрывает валидные Table/Pivot/style/layout/
  Formula/Template fixtures в create/edit/render, включая no-op и повторный save.
- [ ] Записаны воспроизводимые baseline времени/peak memory materialization
  и peak memory/latency первой строки streaming: код, fixture, команды,
  версии, повторные raw measurements; числовой порог до замеров не придумывается.
- [ ] Результаты ручной приёмки задачи 46 записаны; наличие checklist не считается
  успешным прогоном.
- [ ] Проверено решение tech-debt/07, полная поддержка из spec подтверждена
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
