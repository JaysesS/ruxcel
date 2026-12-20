---
title: More examples
recipes:
  workbook: [Create a workbook, Create one empty worksheet named Bugs and save it as bugs.xlsx., Workbook.new]
  cells: [Write cells, Use number for 24 in B2 and text for CSS gremlin in A3., Worksheet.write]
  formula: [Formulas, "B5 holds =SUM(B2:B4). Ruxcel stores the expression without calculating it. This example supplies no cached result.", Formula]
  style: [Styles & formats, "Use bold headers in A1:C1 and a two-decimal format in C2:C4. The stored values stay numeric.", Style]
  table: [Excel tables, Create the BugStats table with filters over A1:C4. TableSpec uses the first row as headers., TableSpec]
  layout: [Sheet layout, "Merge A1:C1, place the data at A2:C5, size column A and freeze the first two rows.", Worksheet.freeze_panes]
  memory: [In-memory I/O, Return XLSX bytes containing the Bugs worksheet and its twelve values., Workbook.to_bytes]
---

Copy a complete Ruxcel script for each task. Each example starts with an empty workbook.
