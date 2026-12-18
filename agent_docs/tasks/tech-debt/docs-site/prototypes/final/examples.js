const bugRows = (reports=24) => [
  ["Bug", "Reports", "Coffees"],
  ["Off by one", reports, 48],
  ["CSS gremlin", 18, 36],
  ["Haunted CI", 32, 96]
];
const reportSetup = 'from ruxcel import Workbook\n\nbook = Workbook.new()\nsheet = book.add_worksheet("Bugs")';
const reportRows = "rows = [\n" + bugRows().map(row =>
  "    [" + row.map(value=>JSON.stringify(value)).join(", ") + "],").join("\n") + "\n]";
const reportSave = 'book.save("bugs.xlsx")';
const reportCode = [reportSetup, reportRows, 'sheet.write_matrix("A1", rows)', reportSave].join("\n");

const integration = {
  pandas: ["pandas", "\"ruxcel[pandas]\"", "Write column labels and data. A named index is omitted. Flatten a MultiIndex before export.", "import pandas as pd",
    `frame = pd.DataFrame(data)
frame["Coffees"] = frame["Coffees"].astype("Int64")
frame.index.name = "id"`],
  arrow: ["Arrow · Table", "\"ruxcel[arrow]\"", "A PyArrow Table supplies the columns. Creating an Excel table is a separate step. Flatten nested types first.", "import pyarrow as pa",
    `frame = pa.table(data)`],
  batch: ["Arrow · RecordBatch", "\"ruxcel[arrow]\"", "A RecordBatch uses the same column order as a Table. Null becomes an empty cell. Flatten nested types first.", "import pyarrow as pa",
    `frame = pa.record_batch(data)`],
  polars: ["Polars", "\"ruxcel[polars]\"", "Pass a Polars DataFrame directly. The Arrow adapter preserves column order and turns nulls into blanks.", "import polars as pl",
    `frame = pl.DataFrame(data)`],
  numpy: ["NumPy", "ruxcel numpy", "Use a two-dimensional, C-contiguous array with native byte order, such as int32. Copy a strided slice with ascontiguousarray first.", "import numpy as np",
    `values = np.array([
    [24, 48], [18, 36], [32, 96]
], dtype=np.int32)`],
  buffer: ["memoryview", "ruxcel", "Use a two-dimensional, C-contiguous numeric buffer with native byte order. A strided slice must be copied first. Only the standard library and Ruxcel are needed.", "from array import array",
    `flat = array("i", [24, 48, 18, 36, 32, 96])
raw = memoryview(flat).cast("B")
values = raw.cast("i", shape=[3, 2])`]
};
const guides = {
  create: ['Create a workbook', 'Track bug reports and the cups of coffee it took to fix them. Write a Python list to a worksheet and save it as an XLSX file.', 'Workbook.new', 'Worksheet.write_matrix', 'Workbook.save'],
  read: ['Read a workbook', 'Open the report in read-only mode. Read a number from B2 and text from A3.', 'Workbook.open_read', 'Worksheet.cell', 'Cell.number', 'Cell.value'],
  edit: ['Edit a workbook', 'The tickets ran from 0 to 24. That makes 25 reports. Fix the off-by-one error in B2 and save a copy. Check warnings for unsupported features.', 'Workbook.open_edit', 'Worksheet.write', 'Workbook.save'],
  templates: ['Render a template', 'Compile a workbook once, then fill its placeholders with values from a Python dictionary.', 'Template.compile', 'Template.render']
};
const templateExample = `from ruxcel import Template, Workbook

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
sheet.write("A1", text="Bug")
sheet.write("B1", text="Reports")
sheet.write("A2", text="{{ root.bug }}")
sheet.write("B2", text="{{ root.reports }}")

template = Template.compile(book)
report = template.render({
    "bug": "Off by one", "reports": 24
})
report.save("report.xlsx")`;

const guideScripts = {create:reportCode, templates:templateExample,
  read:`from ruxcel import Workbook

book = Workbook.open_read("bugs.xlsx")
sheet = book.worksheet("Bugs")
print(sheet.cell("B2").number)
print(sheet.cell("A3").value)`,
  edit:`from ruxcel import Workbook

book = Workbook.open_edit("bugs.xlsx")
sheet = book.worksheet("Bugs")
sheet.write("B2", number=25)
book.save("revised.xlsx")`
};

function exportExample(id) {
  const [, , , module, data] = integration[id];
  const buffer = ['numpy','buffer'].includes(id);
  const columns = `data = {
    "Bug": ["Off by one", "CSS gremlin", "Haunted CI"],
    "Reports": [24, 18, 32],
    "Coffees": [48, None, 96],
}`;
  const write = buffer ? 'sheet.write_matrix("B2", values)' : 'sheet.write_dataframe("A1", frame)';
  return [reportSetup.replace('Workbook\n', 'Workbook\n'+module+'\n'), buffer ? data : columns+'\n'+data, write, reportSave].join('\n');
}

const moreExamples = {
  workbook: ["Create a workbook", "Create one empty worksheet named Bugs.", "Workbook.new",
    `${reportSetup}
${reportSave}`],
  cells: ["Write cells", "Write the number 24 to B2 and the text CSS gremlin to A3.", "Worksheet.write",
    `${reportSetup}
sheet.write("B2", number=24)
sheet.write("A3", text="CSS gremlin")
${reportSave}`],
  formula: ["Formulas", "B5 holds the expression =SUM(B2:B4). A cached result is separate from the expression.", "Formula",
    `${reportSetup}
${reportRows}
sheet.write_matrix("A1", rows)
sheet.write("B5", formula="=SUM(B2:B4)")
${reportSave}`],
  style: ["Styles & formats", "Use bold headers in A1:C1 and a two-decimal format in C2:C4. The stored values stay numeric.", "Style",
    `from ruxcel import Workbook, Font, Style

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
${reportRows}
sheet.write_matrix("A1", rows)
header = Style(font=Font(bold=True))
amount = Style(number_format="0.00")
sheet.range("A1:C1").set_style(header)
sheet.range("C2:C4").set_style(amount)
${reportSave}`],
  table: ["Excel tables", "Create one Excel table named BugStats with headers and filters over A1:C4.", "TableSpec",
    `from ruxcel import Workbook, TableSpec

book = Workbook.new()
sheet = book.add_worksheet("Bugs")
${reportRows}
spec = TableSpec(
    name="BugStats", header_first_row=True
)
sheet.write_matrix("A1", rows, table=spec)
${reportSave}`],
  layout: ["Sheet layout", "Merge A1:C1, place the data at A2:C5, size column A and freeze the first two rows.", "Worksheet.freeze_panes",
    `${reportSetup}
${reportRows}
sheet.merge("A1:C1")
sheet.write("A1", text="Bugs and coffee")
sheet.write_matrix("A2", rows)
sheet.set_column_width("A", 18)
sheet.freeze_panes(2, 0)
${reportSave}`],
  memory: ["In-memory I/O", "Return XLSX bytes containing the Bugs worksheet and its twelve values.", "Workbook.to_bytes",
    `${reportSetup}
${reportRows}
sheet.write_matrix("A1", rows)
payload = book.to_bytes()`]
};
