# 37: Совместимость Pivot table и sortState

Type: task
Status: needs-info
Blocked by: 22, 36, bug-fixes/15

## What to build

Пользователь сохраняет существующие Pivot table parts и sortState при редактировании и получает безопасные ограничения для Pivot source.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md), [ADR-0003](../../../adr/0003-pivot-dependency-rules.md) и [глоссарий Ruxcel](../../../CONTEXT.md). Pivot не создаётся публичным API; после edit помечается для refresh в Excel.

## Acceptance criteria

- [ ] Открытый XLSX с Pivot и sortState сохраняет согласованные package parts и запрашивает refresh.
- [ ] У Pivot source запрещены определённые спецификацией schema-changing операции до изменения Workbook.

## Предыдущая реализация

Patcher сохраняет existing Pivot и sortState parts, выставляет
`refreshOnLoad="1"` у Pivot cache definition и согласованно обновляет source
name при rename Excel Table. Для Table Pivot source запрещены изменения range
и headers; style и totals разрешены.

## Аудит 2026-09-11

Pivot fixture не содержит согласованный package; источник-range, область вывода и удаление зависимых parts не моделируются полностью. См. ADR-0003 и tests/e2e/installed/workbook.py:405.

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Ответы, необходимые для закрытия задачи

- [47 Q1 — стили](47-public-api-decisions.md#q1--вложенные-стили).
- [47 Q2 — Formula/Link/Template](47-public-api-decisions.md#q2--formula-link-и-template-options).
- [47 Q3 — TableSpec](47-public-api-decisions.md#q3--tablespec).
- [47 Q4 — сортировка](47-public-api-decisions.md#q4--сортировка-matrix-и-dataframe).

После ответов снять информационную блокировку; незавершённые технические
зависимости остаются в Blocked by. Уже определённые части можно выполнять
в соответствующих bug-задачах независимо.
