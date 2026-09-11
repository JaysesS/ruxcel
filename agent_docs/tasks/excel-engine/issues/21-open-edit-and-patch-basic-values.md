# 21: Минимальное редактирование открытого XLSX

Type: task
Status: ready-for-agent
Blocked by: 14, bug-fixes/02, bug-fixes/08, bug-fixes/12

## What to build

Пользователь может открыть существующий XLSX для редактирования, изменить text или number и сохранить результат без потери поддерживаемой базовой модели.

## Context

Перед началом полностью прочитать [спецификацию Excel Engine](../spec.md), [ADR-0002](../../../adr/0002-patch-opened-xlsx-packages.md) и [глоссарий Ruxcel](../../../CONTEXT.md). Открытый Workbook сохраняется OOXML Patcher-ом, а не writer-ом нового Workbook.

## Acceptance criteria

- [ ] `open_edit` и `open_edit_bytes` возвращают редактируемый Workbook.
- [ ] Изменение text/number в открытом XLSX сохраняется и доступно после повторного открытия.

## Предыдущая реализация

Добавлены `Workbook.open_edit` и `Workbook.open_edit_bytes`. Их сохранение
патчит исходный XLSX-пакет и заменяет только изменённые text/number ячейки.

## Аудит 2026-09-11

patch_cell требует существующую XML-cell; не все типы и корректные XML-представления поддержаны (src/lib.rs:2678).

Статус переоткрыт по статической сверке кода и спецификации. Ранее выполненная
часть сохранена; критерии требуют повторной приёмки полного обещанного scope.
