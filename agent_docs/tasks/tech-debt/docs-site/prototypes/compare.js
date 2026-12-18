const libraries = [
  {
    name: 'Ruxcel', code: createCode, phases: [[3,4],[11],[12]],
    notes: ['Choose a worksheet explicitly and write a rectangular block at A1.', 'A new Workbook has no sheets. Add Sales explicitly.', 'Give write_matrix the top-left address and the complete list of rows.', 'Pass the destination path to save. No explicit commit is needed.']
  },
  {
    name: 'openpyxl', code: `from openpyxl import Workbook

book = Workbook()
sheet = book.active
sheet.title = "Sales"
${rowsCode()}
for row in rows:
    sheet.append(row)
book.save("sales.xlsx")`,
    phases: [[3,4,5],[12,13],[14]],
    notes: ['Rename the default sheet and append one row at a time.', 'A new workbook comes with a worksheet. Reuse it by changing its title.', 'Each append adds a row at the bottom of the sheet. Here the first one starts at A1.', 'Pass the destination path to save after appending the last row.'],
    note: 'In this local test Ruxcel 0.1.0 read its own file but could not open the file written by openpyxl 3.1.5. The reader raised OSError. The cause is still unknown.',
    url: 'https://openpyxl.readthedocs.io/en/stable/api/openpyxl.worksheet.worksheet.html#openpyxl.worksheet.worksheet.Worksheet.append'
  },
  {
    name: 'XlsxWriter', code: `import xlsxwriter

book = xlsxwriter.Workbook("sales.xlsx")
sheet = book.add_worksheet("Sales")
${rowsCode()}
for i, row in enumerate(rows):
    sheet.write_row(i, 0, row)
book.close()`,
    phases: [[3,4],[11,12],[13]],
    notes: ['Set the path up front. Write each row at an explicit zero-based position.', 'Pass the destination to Workbook, then add a sheet named Sales.', 'Use write_row with a row index and starting column. Here (0, 0) corresponds to A1.', 'The constructor already received the path. Call close to finish the XLSX.'],
    note: 'In this local test Ruxcel 0.1.0 read B2 and A3 from its own file and the XlsxWriter 3.3.6 file.',
    url: 'https://xlsxwriter.readthedocs.io/worksheet.html#worksheet-write-row'
  }
];
let peer = 1;
let phase = 2;
const segments = $('.seg');
const phases = $('.phase');
function focusPhase(index) {
  phase = index;
  selectButton(phases, index);
  const excerpt = $("#excerpt");
  excerpt.replaceChildren();
  excerpt.hidden = index === 0;
  for (const [id, lib] of [['#ruxcel',libraries[0]],['#peer',libraries[peer]]]) {
    if (index) {
      const sample = document.createElement("section");
      const code = lib.code.split("\n");
      sample.innerHTML = `<b>${lib.name}</b><pre>${lib.phases[index-1].map(n => highlight(code[n-1])).join("\n")}</pre>`;
      excerpt.append(sample);
    }
    document.querySelectorAll(id + ' .line').forEach((el,i) => {
      el.classList.toggle('active', !!index && lib.phases[index-1].includes(i+1));
    });
  }
  $('#rux-note').textContent = libraries[0].notes[index];
  $('#peer-note').textContent = libraries[peer].notes[index];
}
function compare(index) {
  peer = index;
  const lib = libraries[peer];
  selectButton(segments, index-1);
  codePanel($('#peer'),lib.name,lib.code);
  $('#source').href = lib.url;
  $('#interop').textContent = lib.note;
  $('#source').innerHTML = lib.name + ' docs ' + icon('external');
  focusPhase(phase);
}
segments.querySelectorAll('button').forEach((button,i) => button.onclick = () => compare(i+1));
phases.querySelectorAll('button').forEach((button,i) => button.onclick = () => focusPhase(i));
codePanel($('#ruxcel'),'Ruxcel',createCode);
$('#table').innerHTML = sheetTable(24);
const requested = new URLSearchParams(location.search).get('from');
const initial = libraries.findIndex(lib => lib.name === requested);
compare(initial > 0 ? initial : 1);
