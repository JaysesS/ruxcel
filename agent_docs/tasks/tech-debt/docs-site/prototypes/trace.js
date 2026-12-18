let units = 24;
let step = 0;
let playback;
const steps = [
  ['Create', 'Start with an empty sheet', 'Create a Workbook and add the Sales worksheet. The four Python rows are ready, but the sheet is still empty.', 3, 4],
  ['Write', 'Capture the entire matrix', 'write_matrix takes a snapshot of all twelve values at A1:C4. Ruxcel keeps them together in an internal WriteBlock until it needs individual cells.', 11, 11],
  ['Change list', 'Change only the Python list', 'Replace the units in the North row with 99. The earlier write captured the original value, so the change stays in Python.', 12, 12],
  ['Read B2', 'Read one cell, unpack the block', '', 13, 14],
  ['Save', 'Save the workbook', 'save writes the workbook to sales.xlsx. It also handles any pending writes, so you can skip the read and save directly after write_matrix.', 15, 15]
];
$('.progress').innerHTML = steps.map(([name],index) =>
  `<button><b aria-hidden="true"></b>${name}</button>`).join('');
const buttons = [...document.querySelectorAll('.progress button')];
const [minus, plus] = document.querySelectorAll('.stepper button');
function updateCode() {
  $('#units').value = units;
  minus.disabled = units === 1;
  plus.disabled = units === 98;
  codePanel($('#code'), 'sales.py', [setupCode,rowsCode(units),writeCode,'rows[1][1] = 99',
    'cell = sheet.cell("B2")', 'print(cell.number)  # ' + units + '.0',saveCode].join('\n'));
}
function show() {
  const [,title,body,start,end] = steps[step];
  $('.progress').style.setProperty('--step', step);
  buttons.forEach((item,i) => {
    item.querySelector('b').innerHTML = i < step ? icon('check') : i+1;
    item.classList.toggle('done', i < step);
    if (i===step) item.setAttribute('aria-current','step');
    else item.removeAttribute('aria-current');
  });
  document.querySelectorAll('.line').forEach((line,i) => {
    line.classList.toggle('active', i+1 >= start && i+1 <= end);
  });
  $('.scene').dataset.step = step;
  $('#input').textContent = 'rows[1][1] = ' + (step < 2 ? units : 99);
  $('#tile').textContent = step < 2 ? units : 99;
  $('#target-type').textContent = ['SALES', 'WRITEBLOCK', 'WRITEBLOCK', 'WORKSHEET','SALES.XLSX'][step];
  $('#b2').textContent = step === 0 ? 'B2 · empty' : 'B2 = ' + units + (step===3 ? '.0' : '');
  $('#counter').textContent = `Step 0${step+1} / 05`;
  $('h2').textContent = title;
  $('.caption p').textContent = body || `Asking for B2 materializes the entire WriteBlock. The number property returns ${units}.0 from the snapshot, even though the Python list now contains 99.`;
  $('#previous').disabled = step === 0;
  $('#next').innerHTML = step === 4 ? 'Replay ' + icon('reset') : 'Next step ' + icon('right');
  $('#play').innerHTML = playback ? icon('pause') + 'Pause' : icon('play') + 'Play';
}
function move(to) {
  clearInterval(playback);
  playback = undefined;
  step = to;
  show();
}
buttons.forEach((button,i) => button.onclick = () => move(i));
$('#previous').onclick = () => move(step-1);
$('#next').onclick = () => move((step+1)%5);
$('#restart').onclick = () => { units = 24; updateCode(); move(0); };
minus.onclick = () => { units--; updateCode(); move(step); };
plus.onclick = () => { units++; updateCode(); move(step); };
$('#play').onclick = () => {
  if (playback) return move(step);
  if (step === 4) step = 0;
  playback = setInterval(() => {
    if (step === 3) move(4);
    else { step++; show(); }
  }, 5200);
  show();
};
updateCode();
show();
