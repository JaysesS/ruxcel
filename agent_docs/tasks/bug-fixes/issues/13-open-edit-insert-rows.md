# 13: open_edit не сериализует вставку строк

Type: task
Status: resolved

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

- [x] Patcher вставляет строки и сдвигает существующие cells в порядке rows.
- [x] Формулы и поддерживаемая row metadata синхронизированы с Workbook IR.
- [x] Regression покрывает `Workbook.open_edit_bytes(...).insert_rows(...).to_bytes()`.

## Answer

Patcher применяет журнал вставок строк к OOXML до cell patches: сдвигает rows,
cells, hyperlinks и поддерживаемые Table refs; formulas и row metadata берёт из IR.

## Checks

- `make lint`
- `make test` (известные несвязанные падения установленных сценариев)
- Изолированная установленная wheel:
  `test_open_edit_insert_rows_updates_ooxml`
