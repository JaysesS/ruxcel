# 37: Совместимость Pivot table и sortState

Type: task
Status: resolved
Blocked by: 22, 36

## What to build

Пользователь сохраняет существующие Pivot table parts и sortState при редактировании и получает безопасные ограничения для Pivot source.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md), [ADR-0003](../../../adr/0003-pivot-dependency-rules.md) и [глоссарий Ruxcel](../../../CONTEXT.md). Pivot не создаётся публичным API; после edit помечается для refresh в Excel.

## Acceptance criteria

- [ ] Открытый XLSX с Pivot и sortState сохраняет согласованные package parts и запрашивает refresh.
- [ ] У Pivot source запрещены определённые спецификацией schema-changing операции до изменения Workbook.

## Answer

Patcher сохраняет existing Pivot и sortState parts, выставляет
`refreshOnLoad="1"` у Pivot cache definition и согласованно обновляет source
name при rename Excel Table. Для Table Pivot source запрещены изменения range
и headers; style и totals разрешены.
