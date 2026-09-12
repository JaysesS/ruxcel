# 09: Layout patch не создаёт пустую строку и не валидирует panes

Type: task
Status: resolved

## Reproduction

```python
edited = Workbook.open_edit("blank-sheet.xlsx")
sheet = edited.worksheet("Sheet1")
sheet.set_row_height(10, 30)
sheet.freeze_panes(1_048_577, 16_385)
edited.to_bytes()
```

## Expected result

Высота задаётся для пустой строки, а недопустимые split-координаты отклоняются
до сохранения.

## Actual result

`patch_layout` ищет существующий `<row>` и завершается ошибкой при пустой
строке. `freeze_panes` сохраняет произвольный `usize`, который позднее
приводится к `u32`/`u16`.

## Acceptance criteria

- [ ] Патчер добавляет отсутствующий row в `sheetData`.
- [ ] `freeze_panes` валидирует допустимые координаты Worksheet.
- [ ] Регрессии проверяют пустой лист и значения за границами Excel.

## Answer

Патчер добавляет отсутствующую строку c высотой в `sheetData`, в том числе на
пустом листе. `freeze_panes` отклоняет rows и columns за границами Worksheet
до сохранения.

## Checks

- `make lint`
- `make test` (известные несвязанные падения установленных сценариев)
- Изолированная установленная wheel:
  `test_open_edit_adds_layout_row_and_rejects_out_of_bounds_panes`
