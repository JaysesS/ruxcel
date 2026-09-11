# 26: Merge и unmerge

Type: task
Status: resolved
Blocked by: 14, 21

## What to build

Пользователь может создать и отменить непересекающийся merge вне Excel Table с предсказуемой судьбой anchor и остальных ячеек.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), правила merge/unmerge и [глоссарий Ruxcel](../../../CONTEXT.md). Merge сохраняет anchor и удаляет values/styles остальных ячеек; unmerge не восстанавливает удалённое.

## Acceptance criteria

- [x] Merge корректно сохраняется в XLSX и запрещает запись в неякорную Cell.
- [x] Пересечение merge с другим merge или Table завершается ValueError до изменения.

## Answer

`Worksheet.merge()` и `unmerge()` поддерживают непересекающиеся A1-диапазоны, сохраняют anchor, удаляют остальные ячейки и сериализуют merge-разметку XLSX.
