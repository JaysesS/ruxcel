# 14: open_edit не создаёт parts для новой Excel Table

Type: task
Status: ready-for-agent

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

- [ ] `open_edit` сериализует добавленную Table как согласованный OOXML package.
- [ ] Regression покрывает `open_edit_bytes(...).add_table(...).to_bytes()`.
