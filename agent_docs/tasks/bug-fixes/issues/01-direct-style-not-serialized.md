# 01: Direct Style не сериализуется при write

Type: task
Status: resolved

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

- [x] Все поддержанные части direct `Style` (`number_format`, bold и color)
  сериализуются при `write(..., style=...)` для каждого поддержанного value
  type.
- [x] Явный `Style.number_format` сохраняет установленный приоритет над
  semantic format.
- [x] Regression-тест открывает созданный XLSX независимым reader-ом и
  проверяет style text-ячейки из reproduction, а также number с font и number
  format.
- [x] Та же проверка проходит для ячейки, изменённой через
  `Workbook.open_edit(...).worksheet(...).write(..., style=...)`.

## Аудит 2026-09-11

Исправление уже поддержанных Font/number_format не ждёт расширения Style API.
[excel-engine/23](../../excel-engine/issues/23-basic-style-and-number-formats.md)
использует этот фикс при полной приёмке; обратная зависимость убрана, чтобы
не образовался цикл. Добавляемые Style-поля сериализуются в рамках задачи 23.

## Answer

`build_xlsx` применяет direct `Style` ко всем поддержанным `CellValue`.
`patch_xlsx` добавляет требуемые OOXML numFmt/font/cellXf и назначает style ID
изменённой существующей ячейке. Регрессия проверяет bytes round-trip и
независимо разбирает OOXML для text/number и best-effort edit.

Проверки: `make lint` проходит; свежесобранный wheel проходит целевой тест.
`make test` остаётся красным на 9 ранее существовавших сценариях вне задачи.
