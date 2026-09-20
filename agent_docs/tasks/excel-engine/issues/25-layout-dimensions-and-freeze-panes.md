# 25: Размеры строк/колонок и freeze panes

Type: task
Status: resolved
Blocked by: 21

## What to build

Пользователь может настроить размеры строк и колонок, а также freeze panes в новом или открытом Workbook.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), matrix scope и [глоссарий Ruxcel](../../../CONTEXT.md). Layout — часть поддерживаемой Workbook IR и обязан сохраняться при round-trip.

## Acceptance criteria

- [ ] Размеры строк и колонок сохраняются в XLSX и читаются после round-trip.
- [ ] Freeze panes сохраняются для нового и открытого Workbook.

## Предыдущая реализация

Worksheet хранит ширины колонок, высоты строк и freeze panes в Workbook IR, читает их из XLSX и сохраняет при создании или patch-save открытой книги.

## Аудит 2026-09-11

Высота отсутствующей строки в open_edit и границы freeze panes исправлены в
[bug-fixes/09](../../bug-fixes/issues/09-layout-patch-and-freeze-validation.md).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.

## Answer

Повторная приёмка подтвердила: Workbook IR, writer и patcher сохраняют widths,
row heights и freeze panes; `open_edit_bytes()` читает их обратно.
