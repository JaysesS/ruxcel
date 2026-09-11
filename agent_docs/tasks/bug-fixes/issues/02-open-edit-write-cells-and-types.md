# 02: Best-effort edit не записывает новые ячейки и типы

Type: task
Status: ready-for-agent

## Reproduction

```python
from ruxcel import Workbook

wb = Workbook.new()
source = wb.add_worksheet("Sheet1")
source.write("A1", text="old")

edited = Workbook.open_edit_bytes(wb.to_bytes())
sheet = edited.worksheet("Sheet1")
sheet.write("B1", text="new")
sheet.write("A2", boolean=True)
edited.to_bytes()
```

## Expected result

`to_bytes()` сохраняет новые `B1` и `A2`; все публично поддержанные
`CellValue` имеют одинаково предсказуемое поведение в best-effort edit.

## Actual result

`patch_cell` ищет только уже существующий `<c r="…">` и умеет заменить лишь
`Text`, `Number` и `Formula`; остальные типы отклоняются. Ошибка возникает при сериализации, а не в момент операции.

## Acceptance criteria

- [ ] Best-effort edit вставляет отсутствующую ячейку в корректную XML-строку.
- [ ] Поведение всех публичных value type определено и покрыто тестом.
- [ ] Неподдерживаемая операция, если она останется, завершается до изменения
  Workbook IR и до `to_bytes()`.
