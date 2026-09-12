# 14: open_edit не создаёт parts для новой Excel Table

Type: task
Status: resolved

## Reproduction

```python
edited = Workbook.open_edit_bytes(source)
edited.worksheet("Sheet1").add_table("A1:B2", TableSpec(header_first_row=True))
edited.to_bytes()
```

## Expected result

Сохранённый XLSX содержит native Excel Table: table part, relationship
worksheet и content type согласованы с Workbook IR.

## Actual result

`patch_xlsx` изменяет только существующие worksheet XML и не умеет создавать
table package parts. Новая Table остаётся только в Workbook IR.

## Acceptance criteria

- [x] `open_edit` сериализует добавленную Table как согласованный OOXML package.
- [x] Regression покрывает `open_edit_bytes(...).add_table(...).to_bytes()`.

## Расширение того же дефекта package lifecycle — 2026-09-11

patch_xlsx обходит только исходные entries; существующий table XML меняется
только при pivot_renames (src/lib.rs:2619). Обычный apply_spec также теряется
при save; это исправляется в той же table-part сериализации.

- [x] Создание и изменение headers/range/name/style/totals согласуют table XML,
  worksheet cells, relationships и content types.
- [x] Проверены существующая и новая Table, no-op/repeated save и оба writer пути.

Удаление после появления ExcelTable.delete проверяется в excel-engine/36;
исправление существующих add/apply_spec не ждёт нового API.

## Answer

Patcher создаёт отсутствующие table parts, content type, worksheet relationship
и `<tableParts>`, а изменённую существующую Table находит по исходному URI
part. IDs не пересекаются с новыми hyperlinks или имеющимися Table; no-op
сохраняет XML Table. Обычный writer применяет TableSpec к сгенерированному
table part тем же путём.

## Checks

- `make lint`
- `make test` — 3 outer tests passed; installed sdist/wheel reproduces 7
  известных несвязанных падений: formula groups, Pivot validation, Template,
  direct format и scan_batches.
- e2e установленного wheel: `test_excel_table_round_trip` и
  `test_open_edit_adds_excel_table`
