# 40: Публичные границы и compatibility verification

Type: task
Status: needs-info
Blocked by: tech-debt/07, 01, 02, 03, 04, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 43, 46, bug-fixes/19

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
- [ ] Проверены исправления bug-fixes/19 и решение tech-debt/07, полная
  поддержка из spec подтверждена таблицей «сценарий → проверка → результат».

Известные дефекты исправляются в указанных bug-задачах; эта задача отвечает
за оставшуюся общую защиту и совокупную приёмку, не заменяя их вторым списком fixes.

## Ответы, необходимые для закрытия задачи

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q2 — Formula/Link/Template](47-public-api-decisions.md#q2--formula-link-и-template-options).
- [47 Q3 — TableSpec](47-public-api-decisions.md#q3--tablespec).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).
- [44 Q3 — границы ядра](44-production-release-gate.md#q3--независимое-ядро).
- [45 Q2 — desktop Excel](45-release-support-matrix.md#q2--desktop-excel).
- [bug-fixes/17 Q1 — лимит fill](../../bug-fixes/issues/17-range-fill-limit.md#q1--лимит-fill).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
