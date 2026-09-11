# 05: Merge открытой книги не очищает внутренние XML-ячейки

Type: task
Status: ready-for-agent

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

- [ ] Merge открытой книги удаляет исходные внутренние ячейки из XML.
- [ ] Большой sparse range не обходится по всем координатам диапазона.
- [ ] Regression-тест проверяет XML и повторное открытие результата.
