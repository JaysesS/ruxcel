# 13: open_edit не сериализует вставку строк

Type: task
Status: ready-for-agent

## Reproduction

```python
edited = Workbook.open_edit_bytes(source)
edited.worksheet("Sheet1").insert_rows(2)
edited.to_bytes()
```

## Expected result

Строки, cells, formulas и поддерживаемая metadata сдвигаются в OOXML так же,
как в Workbook IR.

## Actual result

OOXML patcher умеет заменять только существующие ячейки и не умеет вставлять
либо перемещать `<row>`/`<c>`. После structural edit его XML расходится с IR
или сериализация завершается ошибкой.

## Acceptance criteria

- [ ] Patcher вставляет строки и сдвигает существующие cells в порядке rows.
- [ ] Формулы и поддерживаемая row metadata синхронизированы с Workbook IR.
- [ ] Regression покрывает `Workbook.open_edit_bytes(...).insert_rows(...).to_bytes()`.
