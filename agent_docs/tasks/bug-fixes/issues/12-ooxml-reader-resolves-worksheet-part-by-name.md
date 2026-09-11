# 12: OOXML reader привязан к `sheetN.xml`

Type: task
Status: ready-for-agent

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

- [ ] Все OOXML reader и patcher-операции используют resolved part URI.
- [ ] Regression fixture использует неплотное или переименованное имя sheet part.
- [ ] Связывание по SheetId/package part URI проверяется до изменения Workbook.
