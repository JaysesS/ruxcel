# 10: ReadWorkbook позволяет mutation

Type: task
Status: ready-for-agent
## Reproduction

```python
from ruxcel import Workbook

workbook = Workbook.new()
workbook.add_worksheet("Sheet1")
read_only = Workbook.open_read_bytes(workbook.to_bytes())
read_only.worksheet("Sheet1").write("A1", text="unexpected")
```

## Expected result

`ReadWorkbook` предоставляет только read-интерфейс: mutation и save недоступны.

## Actual result

`ReadWorkbook.worksheet()` создаёт тот же изменяемый `Worksheet`, что и
`Workbook.worksheet()`, поэтому `write`, `clear`, style и layout-операции
доступны для read-only книги.

## Acceptance criteria

- [ ] Worksheet, полученный из `ReadWorkbook`, не предоставляет mutation API.
- [ ] Попытка mutation завершается `TypeError` до изменения состояния.
- [ ] Регрессия проверяет, что read-accessors по-прежнему работают.
