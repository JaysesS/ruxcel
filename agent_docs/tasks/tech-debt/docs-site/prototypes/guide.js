const recipes = {
  create: ['Create', 'Create a workbook', 'Turn a list of Python rows into a sales report. Add a worksheet, write the data and save the workbook as an XLSX file.', 'create.py', 'sales.xlsx', 'The first row holds the column names. All four rows are written in one call.'],
  read: ['Read', 'Read a cell', 'Open sales.xlsx from the create example in read-only mode. Select a cell in the preview to change the Python expression.', 'read.py', 'sales.xlsx', 'Every cell has a string value. For numeric cells, number gives you a float.'],
  edit: ['Edit', 'Edit a workbook', 'Open sales.xlsx from the create example, update the units in B2 and save a separate copy.', 'edit.py', 'revised.xlsx', 'Editing is best effort. Keep the original file and check warnings about unsupported workbook features.']
};
let recipe;
function inspect(address) {
  const button = document.querySelector(`[data-cell="${address}"]`);
  $("#cells").querySelectorAll('button').forEach(el => {
    el.classList.toggle('selected',el===button);
    el.setAttribute('aria-pressed',el===button);
  });
  const numeric = button.parentElement.classList.contains('number');
  const attr = numeric ? 'number' : 'value';
  const display = numeric ? button.textContent + '.0' : JSON.stringify(button.textContent);
  $('.readout').innerHTML = `<b>${address}</b> cell.${attr} → ${display} <span>${numeric ? 'NUMBER' : 'TEXT'}</span>`;
  if (recipe === 'read') {
    codePanel($('#code'), 'read.py', `from ruxcel import Workbook

book = Workbook.open_read("sales.xlsx")
sheet = book.worksheet("Sales")
cell = sheet.cell("${address}")
print(cell.${attr})  # ${display}`);
  }
  if ($('#picked')) {
    const row = button.closest('tr').rowIndex;
    const col = button.closest('td').cellIndex;
    $('#picked-address').textContent = address;
    $('#picked').style.transform = `translate(${40 * (row + col)}px, ${74 + 20 * (row - col)}px)`;
    const table = button.closest('table');
    table.querySelectorAll('th').forEach(header => {
      header.classList.toggle('marked', header === table.rows[0].cells[col] || header === table.rows[row].cells[0]);
    });
    const lineNumber = {create: 5 + row, read: 5, edit: address === 'B2' ? 5 : 0}[recipe];
    document.querySelectorAll('#code .line').forEach(line =>
      line.classList.toggle('active', Number(line.dataset.num) === lineNumber));
  }
}
function renderGuide() {
  const id = location.hash.slice(1);
  if (id === 'reference' && recipe) return;
  recipe = Object.hasOwn(recipes, id) ? id : 'create';
  document.querySelectorAll('.group a').forEach(link => {
    if (link.hash === '#' + recipe) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  });
  const [topic, title, subtitle, filename, xlsx, tip] = recipes[recipe];
  $('#topic').textContent = topic;
  $('h1').textContent = title;
  $('#subtitle').textContent = subtitle;
  $('#filename').textContent = xlsx;
  $('#tip').textContent = tip;
  selectButton($('.mobile'), Object.keys(recipes).indexOf(recipe));
  if (recipe !== 'read') codePanel($('#code'), filename, recipe === 'create' ? createCode :
    `from ruxcel import Workbook

book = Workbook.open_edit("sales.xlsx")
sheet = book.worksheet("Sales")
sheet.write("B2", number=30)
book.save("revised.xlsx")`);
  $('#cells').innerHTML = sheetTable(recipe === 'edit' ? 30 : 24, true);
  inspect('B2');
  if (id !== 'reference') window.scrollTo(0,0);
}
$('#cells').onclick = event => {
  const address = event.target.dataset.cell;
  if (address) inspect(address);
};
document.querySelectorAll('.mobile button').forEach((btn, i) => {
  btn.onclick = () => location.hash = Object.keys(recipes)[i];
});
window.addEventListener('hashchange', renderGuide);
renderGuide();

const dialog = $('dialog');
const notes = Array.from(document.querySelectorAll('details'));
const entries = [...document.querySelectorAll('.group a'),...notes].map(el =>
  [el.querySelector('summary')?.textContent || el.textContent, el.getAttribute('href') || '#reference', notes.indexOf(el)]);
function results() {
  const term = $('input').value.trim().toLowerCase();
  $('#results').replaceChildren();
  for (const [name, url, note] of entries) {
    if (!name.toLowerCase().includes(term)) continue;
    const link = document.createElement('a');
    link.href = url;
    link.innerHTML = name + icon('next');
    link.onclick = () => {
      dialog.close();
      if (note >= 0) {
        notes[note].open = true;
        notes[note].querySelector('summary').focus();
      }
    };
    $('#results').append(link);
  }
  if (!$('#results').children.length) $('#results').textContent = "No matching guides or API notes.";
}
$('#search').onclick = () => {
  $('input').value = '';
  results();
  dialog.showModal();
};
$('dialog button').onclick = () => dialog.close();
$('input').oninput = results;
document.addEventListener('keydown', event => {
  if (!dialog.open && event.key === '/') {
    event.preventDefault();
    $('#search').click();
  } else if (event.key === 'Enter' && event.target === $('input')) $('#results a')?.click();
});
