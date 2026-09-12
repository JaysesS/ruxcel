# 05: Merge открытой книги не очищает внутренние XML-ячейки

Type: task
Status: resolved

## Reproduction

```python
edited = Workbook.open_edit("source-with-a1-and-b1.xlsx")
sheet = edited.worksheet("Sheet1")
sheet.merge("A1:B1")
result = edited.to_bytes()
```

## Expected result

`B1` удалена из OOXML, а merge содержит только anchor `A1`.

## Actual result

`merge()` удаляет внутренние значения только из Workbook IR. `patch_xlsx`
добавляет merge, но не получает clear-патчи для старых XML-ячеек.

## Acceptance criteria

- [x] Merge открытой книги удаляет исходные внутренние ячейки из XML.
- [x] Большой sparse range не обходится по всем координатам диапазона.
- [x] Regression-тест проверяет XML и повторное открытие результата.

## Answer

Merge фильтрует только существующие IR/XML-ячейки, удаляя их values, styles и
hyperlink metadata вне anchor. Полный диапазон не materialize.

Проверки: `make lint` проходит; свежий wheel проходит целевую regression.
`make test` остаётся красным на 9 ранее существовавших сценариях вне задачи.
