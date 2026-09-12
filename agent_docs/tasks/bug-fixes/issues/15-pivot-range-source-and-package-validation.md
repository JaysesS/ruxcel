# 15: Pivot range source и package consistency не валидируются

Type: task
Status: resolved

## Problem

Pivot metadata reader учитывает только `worksheetSource/@name` для Excel Table.
Pivot с обычным `worksheetSource/@sheet` и `@ref` не попадает в Workbook IR,
поэтому `insert_rows()` не отказывает при затрагивании его source range.
Также patcher не проверяет, что Pivot parts имеют согласованные relationships и
`[Content_Types].xml` до записи результата.

## Acceptance criteria

- [x] Reader хранит source range и output sheet Pivot по resolved OOXML parts.
- [x] Structural edit, затрагивающий range source Pivot, завершается ValueError до изменения.
- [x] Несогласованный Pivot package завершается ошибкой до сохранения.

## Comments

`tests/e2e/installed/workbook.py::test_open_edit_marks_pivot_cache_for_refresh`
синтезирует `pivotCacheDefinition1.xml` без relationship и content type. Его
нельзя включить в независимую package validation, пока Pivot fixture не станет
согласованным OOXML package.

## Дополнение 2026-09-11

- [x] Worksheet.clear отказывает, если удаляемая source Table нужна Pivot
  другого листа; допустимая очистка удаляет Pivot parts и неиспользуемые caches
  с согласованными relationships/content types (ADR-0003).
- [x] insert_rows проверяет также область вывода Pivot.
- [x] Неполный cache fixture заменён валидным связанным package; независимая
  ZIP/XML проверка выполняется после сохранения.

## Answer

Reader разрешает Pivot через `workbook.xml` cacheId, workbook/worksheet
relationships и `pivotTableDefinition`; проверяет связанные parts и content
types до сохранения. `insert_rows` защищает source/output, а `Worksheet.clear`
удаляет Pivot table, cache definition и records только когда cache больше не
используется. E2E fixture проверяет валидный package и ZIP/XML после очистки.

## Checks

- `make lint` — passed.
- e2e установленного wheel без кэша: `test_open_edit_marks_pivot_cache_for_refresh`
  и `test_open_edit_validates_pivot_ranges_and_package` — passed.
- `make test` прерван после 7:37: fixture до выполнения тестов завис при
  установке sdist/wheel type-check environment; assertion failures не получены.
