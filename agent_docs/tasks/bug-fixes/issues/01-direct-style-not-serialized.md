# 01: Direct Style не сериализуется при write

Type: task
Status: ready-for-agent
Blocked by: 23

## Reproduction

```python
from ruxcel import Font, Style, Workbook

wb = Workbook.new()
ws = wb.add_worksheet("Sheet1")
ws.write("A6", text="bobik", style=Style(font=Font(bold=True, color="#8c0671")))
wb.save("test.xlsx")
```

## Expected result

В `test.xlsx` ячейка `A6` отображается bold с цветом `#8c0671`.

## Actual result

Текст записывается без заданного font. Root cause: writer сохраняет `Style` в
Workbook state, но при serializing text вызывает `write_string` без Excel
`Format`; numeric writer передаёт только `number_format` и также теряет font.
В режиме best-effort edit `patch_xlsx` вовсе не применяет `state.styles`.

## Acceptance criteria

- [ ] Все поддержанные части direct `Style` (`number_format`, bold и color)
  сериализуются при `write(..., style=...)` для каждого поддержанного value
  type.
- [ ] Явный `Style.number_format` сохраняет установленный приоритет над
  semantic format.
- [ ] Regression-тест открывает созданный XLSX независимым reader-ом и
  проверяет style text-ячейки из reproduction, а также number с font и number
  format.
- [ ] Та же проверка проходит для ячейки, изменённой через
  `Workbook.open_edit(...).worksheet(...).write(..., style=...)`.
