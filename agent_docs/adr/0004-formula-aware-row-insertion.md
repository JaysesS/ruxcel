# Formula-aware row insertion

`Worksheet.insert_rows` обновляет только распознанные A1-ссылки и диапазоны,
включая absolute/mixed ссылки и quoted sheet names. Внешние workbook-ссылки,
3D references и другая нераспознанная конструкция формулы отклоняются до
изменений, а не переписываются эвристически.
