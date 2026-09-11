# 03: Clear с последующей записью теряет данные при best-effort edit

Type: task
Status: ready-for-agent

## Reproduction

```python
edited = Workbook.open_edit("source.xlsx")
sheet = edited.worksheet("Sheet1")
sheet.clear()
sheet.write("A1", text="replacement")
result = edited.to_bytes()
```

## Expected result

В итоговом листе остаётся `A1 = "replacement"`; прежние ячейки удалены.

## Actual result

`Worksheet.clear()` добавляет лист в `clear_sheets`, а `patch_xlsx` очищает
`sheetData` и пропускает `patches` этого листа.

## Acceptance criteria

- [ ] Очистка листа удаляет исходные данные и layout согласно API.
- [ ] Записи, выполненные после `clear()`, сериализуются.
- [ ] Проверка покрывает `open_edit_bytes`, чтобы не зависеть от файловой I/O.
