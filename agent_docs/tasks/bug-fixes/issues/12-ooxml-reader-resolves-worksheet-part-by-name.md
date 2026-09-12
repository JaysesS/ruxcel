# 12: OOXML reader привязан к `sheetN.xml`

Type: task
Status: resolved

## Reproduction

Открыть корректный XLSX, в котором relationship из `xl/workbook.xml.rels`
указывает лист на part с именем, отличным от `xl/worksheets/sheetN.xml`.

## Expected result

Reader сопоставляет worksheet с OOXML part по resolved relationship URI, а не
по порядковому имени файла.

## Actual result

`read_links`, `read_layout`, `read_merges` и patcher строят путь как
`xl/worksheets/sheet{n}.xml`. Корректная книга с иным именем part не
открывается или получает metadata другого листа.

## Acceptance criteria

- [x] Все OOXML reader и patcher-операции используют resolved part URI.
- [x] Regression fixture использует неплотное или переименованное имя sheet part.
- [x] Связывание по SheetId/package part URI проверяется до изменения Workbook.

## Аудит 2026-09-11

Resolver worksheet_part_paths/sheet_part уже существует (src/lib.rs:4644)
и используется streaming/formula reader. Переиспользовать его при исправлении
остальных reader/patcher путей.

## Answer

Reader и patcher получают part URI из relationship workbook, включая вложенные
worksheet parts и их sibling relationship parts. Двухлистовый fixture отличает
SheetId/URI от порядкового имени и проверяет metadata, Table и patch до mutation.

## Checks

- `make lint`
- `make test` (известные несвязанные падения установленных сценариев)
- Изолированная установленная wheel:
  `test_open_edit_resolves_renamed_worksheet_part`
