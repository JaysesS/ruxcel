# 03: Clear с последующей записью теряет данные при best-effort edit

Type: task
Status: resolved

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

- [x] Очистка листа удаляет исходные данные и layout согласно API.
- [x] Записи, выполненные после `clear()`, сериализуются.
- [x] Проверка покрывает `open_edit_bytes`, чтобы не зависеть от файловой I/O.

## Answer

После `clear()` patcher очищает sheet data и связанные hyperlinks/Table parts,
затем применяет последующие write-операции. Пустой `<sheetData/>` также
преобразуется в корректный контейнер для новой ячейки.

Проверки: `make lint` проходит; свежий wheel проходит две целевые regressions.
`make test` остаётся красным на 9 ранее существовавших сценариях вне задачи.
