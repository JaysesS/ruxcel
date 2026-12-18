function sheetView(kind) {
  const isBuffer = kind==='numpy' || kind==='buffer';
  const file = kind==='templates' ? 'report.xlsx' : kind==='edit' ? 'revised.xlsx' : 'bugs.xlsx';
  const body = kind==='templates' ? [['Bug','Reports'],['Off by one',24]]
    : isBuffer ? [['','',''],['',24,48],['',18,36],['',32,96]] : bugRows(kind==='edit' ? 25 : 24);
  if (Object.hasOwn(integration,kind) && !isBuffer) body[2][2]='';
  const target = Object.hasOwn(integration,kind) && !isBuffer ? 'C3' : 'B2';
  return `<section class="sheet-view" data-initial="${target}">
    <div class="panel-top"><span>${icon('sheet')}${file}</span><small>Preview</small></div>
    <div class="paper">
      <div class="sheet-name">${icon('grid')} Bugs<small>Select a cell or code value</small></div>
      <table class="worksheet" aria-label="Bugs worksheet"><thead><tr><th></th>${body[0].map((_,i)=>`<th scope="col">${'ABC'[i]}</th>`).join('')}</tr></thead>
      <tbody>${body.map((row,i)=>`<tr><th scope="row">${i+1}</th>${row.map((v,j)=>{
        const address='ABC'[j]+(i+1);
        const cell = isBuffer && v==='' ? '' : `<button data-cell="${address}">${v}</button>`;
        return `<td class="${typeof v}">${cell}</td>`;
      }).join('')}</tr>`).join('')}</tbody></table>
      <div class="cell-result"><strong></strong><span></span><button class="source-link">${icon('code')}<span></span></button></div>
    </div></section>`;
}

// Match literals in worksheet order. Data frames are column-oriented, buffers are row-oriented.
function markSources(box, kind, addresses) {
  const sources = new Map();
  const buffer = ['numpy','buffer'].includes(kind);
  const ordered = [...addresses];
  if (!buffer && Object.hasOwn(integration,kind)) ordered.sort();
  let input;
  for (const line of box.querySelectorAll('.line')) {
    const text = line.textContent;
    const statement = text.trimStart();
    let targets;
    if (kind==='create' && statement.startsWith('[')) targets = ordered.splice(0,3);
    else if (kind==='numpy' && statement.startsWith('[')) targets = ordered;
    else if (kind==='buffer' && text.startsWith('flat =')) targets = [null,...ordered]; // Skip the array type code.
    else if (statement.startsWith('"') && kind==='templates') targets = ['A2','A2','B2','B2'];
    else if (statement.startsWith('"')) targets = ordered.splice(0,4);
    else if (text.startsWith('sheet.write(')) targets = [null,text.split('"')[1]];
    else if (text.startsWith('print(sheet.cell(')) targets = [text.split('"')[1]];
    else if (text.startsWith('book = Workbook.open_')) targets = ['input'];
    else if (text.startsWith('sheet.write_')) targets = [text.split('"')[1]];
    else continue;

    // Keep the Python text, including whitespace, intact for selection and copying.
    const parts = text.split(/("[^"]*"|\bNone\b|\b\d+\b)/g);
    line.innerHTML = parts.map((part,i)=>{
      const address = i%2 ? targets[(i-1)/2] : null;
      if (!address) return highlight(part);
      return '<span role="button" tabindex="0" data-target="'+address+'">'+highlight(part)+'</span>';
    }).join('');
    for (const token of line.querySelectorAll('[data-target]')) {
      const address=token.dataset.target;
      if (address==='input') input=token;
      else if (!text.startsWith('sheet.write_')) sources.set(address,token);
    }
  }
  // Other cells in Read and Edit come from the input file, not a read or write call.
  for (const address of addresses) if (!sources.has(address) && input) sources.set(address,input);
  return {sources,input};
}

function linkPreview(box, kind) {
  const sheet = box.nextElementSibling;
  const cells = new Map([...sheet.querySelectorAll('[data-cell]')].map(cell=>[cell.dataset.cell,cell]));
  const {sources,input} = markSources(box,kind,[...cells.keys()]);
  const result = sheet.querySelector('.cell-result');
  const sourceLink = result.querySelector('button');
  let selected;

  function setSource(address, token) {
    const cell = cells.get(address);
    const label = address+', '+(cell.textContent || 'blank')+', '+(token===input?'from bugs.xlsx, ':'')+
      'show line '+token.closest('.line').dataset.num;
    cell.setAttribute('aria-label',label);
    cell.title = label;
    cell.onclick = ()=>select(address,token,token);
  }

  function select(address, token, destination) {
    const cell = cells.get(address);
    const line = token.closest('.line');
    const number = line.dataset.num;
    if (selected) setSource(selected,sources.get(selected));
    selected = address;
    setSource(address,token);
    sheet.querySelector('.picked')?.classList.remove('picked');
    box.querySelector('.active')?.classList.remove('active');
    box.querySelector('.linked')?.classList.remove('linked');
    line.classList.add('active');
    token.classList.add('linked');
    cell.closest('td').classList.add('picked');
    const type = cell.closest('td').classList.contains('number') ? 'Number' : 'Text';
    result.querySelector('strong').textContent = address;
    result.querySelector('span').textContent = cell.textContent ? type+' · '+cell.textContent : 'Blank · null';
    sourceLink.querySelector('span').textContent = 'Line '+number;
    sourceLink.setAttribute('aria-label','View source for '+address+' on line '+number);
    sourceLink.onclick = ()=>select(address,token,token);
    if (!destination) return;
    destination.focus({preventScroll:true});
    destination.scrollIntoView({
      block:'nearest',inline:'nearest',
      behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'
    });
  }

  for (const [address,token] of sources) setSource(address,token);
  for (const token of box.querySelectorAll('[data-target]')) {
    const address = token.dataset.target;
    const label = token===input ? 'Show a cell from bugs.xlsx' : 'Show '+address+' in preview';
    token.title = label;
    token.setAttribute('aria-label',token.textContent+', '+label);
    token.onkeydown = event=>{
      if (event.key==='Enter'||event.key===' ') {
        event.preventDefault();
        token.click();
      }
    };
  }
  box.querySelector('code').onclick = event=>{
    if (event.detail && !getSelection().isCollapsed) return;
    const line = event.target.closest('.line');
    const token = event.target.closest('[data-target]') || line?.querySelector('.linked') || line?.querySelector('[data-target]');
    if (!token) return;
    const address = token===input ? (sources.get(selected)===input ? selected : 'A1') : token.dataset.target;
    select(address,token,cells.get(address));
  };
  select(sheet.dataset.initial,sources.get(sheet.dataset.initial));
}
