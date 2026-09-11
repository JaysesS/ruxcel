# 15: Pivot range source и package consistency не валидируются

Type: task
Status: ready-for-agent

## Problem

Pivot metadata reader учитывает только `worksheetSource/@name` для Excel Table.
Pivot с обычным `worksheetSource/@sheet` и `@ref` не попадает в Workbook IR,
поэтому `insert_rows()` не отказывает при затрагивании его source range.
Также patcher не проверяет, что Pivot parts имеют согласованные relationships и
`[Content_Types].xml` до записи результата.

## Acceptance criteria

- [ ] Reader хранит source range и output sheet Pivot по resolved OOXML parts.
- [ ] Structural edit, затрагивающий range source Pivot, завершается ValueError до изменения.
- [ ] Несогласованный Pivot package завершается ошибкой до сохранения.

## Comments

`tests/e2e/installed/workbook.py::test_open_edit_marks_pivot_cache_for_refresh`
синтезирует `pivotCacheDefinition1.xml` без relationship и content type. Его
нельзя включить в независимую package validation, пока Pivot fixture не станет
согласованным OOXML package.

## Дополнение 2026-09-11

- [ ] Worksheet.clear отказывает, если удаляемая source Table нужна Pivot
  другого листа; допустимая очистка удаляет Pivot parts и неиспользуемые caches
  с согласованными relationships/content types (ADR-0003).
- [ ] insert_rows проверяет также область вывода Pivot.
- [ ] Неполный cache fixture заменён валидным связанным package; независимая
  ZIP/XML проверка выполняется после сохранения.
