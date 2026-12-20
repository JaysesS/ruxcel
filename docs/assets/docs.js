const $ = selector => document.querySelector(selector);
const icons = {
  grid: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
  search: '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
  book: '<path d="M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14"/>',
  copy: '<rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2"/>',
  check: '<path d="m4 12 5 5L20 6"/>',
  right: '<path d="M3 12h17m-7-7 7 7-7 7"/>',
  left: '<path d="M21 12H4m7-7-7 7 7 7"/>',
  next: '<path d="m9 6 6 6-6 6"/>',
  plus: '<path d="M5 12h14M12 5v14"/>',
  minus: '<path d="M5 12h14"/>',
  edit: '<path d="m3 21 5-1L21 7l-4-4L4 16ZM14 6l4 4"/>',
  sheet: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9h18M3 14h18M9 9v11"/>',
  code: '<path d="m7 7-5 5 5 5M17 7l5 5-5 5M14 4l-4 16"/>',
  layers: '<path d="m2 7 10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5"/>',
  compare: '<path d="M3 8h17l-5-5M21 16H4l5 5"/>',
  play: '<path fill="currentColor" d="M6 4v16l13-8Z"/>',
  pause: '<path stroke-width="4" d="M8 5v14M16 5v14"/>',
  reset: '<path d="M4 10a8 8 0 1 1 1 7M4 4v6h6"/>',
  external: '<path d="M5 19 19 5M6 5h13v13"/>',
  file: '<path d="M5 2h9l5 5v15H5ZM14 2v6h5M9 13h6M9 17h4"/>',
  close: '<path d="m5 5 14 14M5 19 19 5"/>'
};
const icon = name => `<svg class="icon" aria-hidden="true" viewBox="0 0 24 24">${icons[name]}</svg>`;
Object.assign(icons, {
  chart:'<path d="M3 3v18h18M8 16v-5m5 5V5m5 11V8"/>',
  timer:'<circle cx="12" cy="14" r="8"/><path d="M10 2h4m-2 4V2m6 6 2-2m-8 8 3-4"/>',
  memory:'<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3M9 9h6v6H9z"/>'
});
function highlight(line) {
  return line.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replace(/"[^"]*"|#[^\n]*|\b(?:from|import|in|for|as)\b|\b\d+\b|\b\w+(?=\()/g, word => {
    const kind = word.startsWith('"') ? 'str' : word.startsWith('#') ? 'comment'
      : /^\d/.test(word) ? 'num' : /^(import|in|from|as|for)$/.test(word) ? 'kw' : 'fn';
    return `<span class="${kind}">${word}</span>`;
  });
}
function codePanel(el, label, source) {
  el.innerHTML = `<div class="panel-top"><span>${icon('code')}${label}</span>
    <button class="copy" aria-label="Copy ${label}">${icon('copy')}Copy</button></div>
    <pre tabindex="0" aria-label="${label} code"><code>${source.split('\n').map((line,i) =>
      `<span class="line" data-num="${i+1}">${highlight(line)}</span>`).join('\n')}</code></pre>
    <span class="sr" role="status"></span>`;
  const button = el.querySelector('button');
  let timer;
  button.onclick = async () => {
    try {
      await navigator.clipboard.writeText(source);
      button.innerHTML = icon('check') + "Copied";
      button.classList.add('success');
      el.querySelector('[role=status]').textContent = 'Code copied';
    } catch {
      const range = document.createRange();
      range.selectNodeContents(el.querySelector('code'));
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      button.textContent = 'Ctrl / ⌘ C';
      el.querySelector('[role=status]').textContent = 'Code selected. Press Control or Command and C to copy.';
    }
    clearTimeout(timer);
    timer = setTimeout(() => {
      button.classList.remove('success');
      button.innerHTML = icon('copy') + "Copy";
      el.querySelector('[role=status]').textContent = '';
    }, 2500);
  };
}
function selectButton(container, index) {
  container.querySelectorAll('button').forEach((el,i) => el.setAttribute('aria-pressed',i===index));
  container.style.setProperty('--pos',index);
}
// Match literals in worksheet order. Data frames are column-oriented, buffers are row-oriented.
function markSources(box, kind, addresses) {
  const sources = new Map();
  const buffer = ['numpy','buffer'].includes(kind);
  const ordered = [...addresses];
  if (!buffer && ['pandas','arrow','batch','polars'].includes(kind)) ordered.sort();
  let input;
  for (const line of box.querySelectorAll('.line')) {
    const text = line.textContent;
    const statement = text.trimStart();
    let targets;
    if (kind==='create' && statement.startsWith('[')) targets = ordered.splice(0,3);
    else if (kind==='numpy' && statement.startsWith('values =')) targets = ordered;
    else if (kind==='buffer' && text.startsWith('flat =')) targets = [null,...ordered]; // Skip the array type code.
    else if (text.startsWith('report = template.render')) targets = ['A2','A2','B2','B2'];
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

const finder=$('dialog');
const query=$('dialog input');
function search() {
  const q=query.value.trim().toLowerCase();
  const matches=entries.filter(([label,,,keywords])=>(label+' '+(keywords||'')).toLowerCase().includes(q));
  if(q) matches.sort((a,b)=>Number(b[0].toLowerCase().includes(q))-Number(a[0].toLowerCase().includes(q)));
  $('#results').innerHTML=matches.map(([label,route,section])=>`<a href="${route}"><span>${label}</span><small>${section}</small></a>`).join('') || '<p>No matching pages. Try “write_matrix”.</p>';
}
$('#search').onclick=()=>{query.value='';search();finder.showModal();query.focus();};
query.oninput=search;
$('dialog form').onsubmit=e=>{
  if(e.submitter===null) e.preventDefault();
};
finder.onkeydown=e=>{
  const links=[query,...$('#results').querySelectorAll('a')];
  const index=links.indexOf(document.activeElement);
  if(e.key==='Enter' && index===0) {e.preventDefault(); links[1]?.click();}
  if(e.key==='ArrowDown'||e.key==='ArrowUp') {
    e.preventDefault();
    links[(index+(e.key==='ArrowDown'?1:-1)+links.length)%links.length].focus();
  }
};
finder.onclick=e=>{ if(e.target.closest('a')||e.target===finder) finder.close(); };
const menu=$('#menu');
function toggleMenu(open) {
  $('#sections').classList.toggle('open',open);
  menu.setAttribute('aria-expanded',open);
}
menu.onclick=()=>toggleMenu(!$('#sections').classList.contains('open'));
document.addEventListener('keydown',e=>{
  if(!e.target.matches('input,textarea,select,[contenteditable]')&&e.key==='/'&&!finder.open&&!e.metaKey&&!e.ctrlKey&&!e.altKey) {e.preventDefault();$('#search').click();}
  if(e.key==='Escape'&&!finder.open&&$('#sections').classList.contains('open')) {toggleMenu(false);menu.focus();}
});

document.documentElement.classList.add('js');
document.querySelectorAll('[data-icon]').forEach(el => el.innerHTML = icon(el.dataset.icon));
for (const el of document.querySelectorAll('.snippet')) {
  codePanel(el,el.dataset.label,el.querySelector('code').textContent);
  const split = el.closest('.split');
  if (!split) continue;
  for (const cell of split.querySelectorAll('[data-cell]')) {
    const button = document.createElement('button');
    button.dataset.cell = cell.dataset.cell;
    button.textContent = cell.textContent;
    cell.replaceWith(button);
  }
  linkPreview(el,split.dataset.preview);
}

const root = new URL(document.documentElement.dataset.root,location.href);
const entries = [...document.querySelectorAll('#index a')].map(a =>
  [a.textContent,a.href,a.dataset.section,a.dataset.keywords]);
fetch(new URL('search/search_index.json',root)).then(r=>r.json()).then(index=>{
  for (const {location: path,text} of index.docs) {
    if (!path.startsWith('api/#ruxcel.')) continue;
    const label=path.split('#ruxcel.')[1];
    entries.push([label,new URL(path,root).href,'API Reference',text]);
  }
  if (finder.open) search();
});
const chooser=$('.mobile-select select');
if(chooser) chooser.onchange=()=>{location.href=chooser.value;};
const reference=$('.reference');
if(reference) {
  for(const heading of reference.querySelectorAll('h4.doc-heading, #ruxcel\\.scan_batches')) {
    const member=heading.closest('.doc-object');
    const details=document.createElement('details');
    const summary=document.createElement('summary');
    const code=document.createElement('code');
    code.textContent=heading.id.replace('ruxcel.','').replace('.__new__','(…)');
    summary.append(code);
    const overloads=member.querySelectorAll('.doc-overloads .doc-signature');
    if(overloads.length>1) {
      const count=document.createElement('small');
      count.textContent=overloads.length+' signatures';
      summary.append(count);
    }
    details.id=heading.id;
    heading.removeAttribute('id');
    member.before(details);
    details.append(summary,member);
  }
  const version = $('#api-version');
  for(const group of reference.querySelectorAll('.doc-class')) {
    const list=group.querySelector('.doc-children');
    if(!list) continue;
    const label=document.createElement('p');
    const count=list.querySelectorAll('details').length;
    label.className='meta';
    label.textContent=version.textContent+' · '+count+(count===1?' entry':' entries');
    list.before(label);
  }
  version.hidden=true;
}
function reveal() {
  const target=document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if(reference) {
    const group=(target?.closest('.doc-class') || (!target && document.getElementById('ruxcel.Workbook').closest('.doc-class')));
    const id=group?.querySelector('h3')?.id||'module';
    for(const obj of reference.querySelectorAll('.doc-class')) obj.hidden=obj!==group;
    for(const child of reference.children) {
      if(!child.classList.contains('doc-module')) child.hidden=!!group;
    }
    const scan=document.getElementById('ruxcel.scan_batches');
    scan.hidden=!!group;
    chooser.value='#'+id;
    for(const a of document.querySelectorAll('aside a')) {
      if(a.hash==='#'+id) a.setAttribute('aria-current','page');
      else a.removeAttribute('aria-current');
    }
  }
  if(target?.matches('details')) target.open=true;
  if(target) target.scrollIntoView({block:'start'});
}
window.addEventListener('hashchange',reveal);
reveal();

if(document.documentElement.dataset.versions) {
  fetch(new URL("versions.json",root)).then(r=>r.json()).then(({current,latest,routes})=>{
    const select=$("#version");
    const dev=current==="dev" ? select.options[0].textContent : "dev";
    select.replaceChildren();
    for(const version of Object.keys(routes)) {
      const label=version==="dev" ? dev : version==="latest" ? "latest · "+latest : version;
      select.add(new Option(label,version,false,version===current));
    }
    select.disabled=false;
    select.onchange=()=>{
      const version=select.value;
      const path=location.pathname.slice(root.pathname.length).replace(/index\.html$/,"");
      const pages=routes[version];
      const target=new URL("../"+version+"/",root);
      if(Object.hasOwn(pages,path)) {
        target.pathname+=path;
        if(pages[path].includes(decodeURIComponent(location.hash.slice(1)))) target.hash=location.hash;
      }
      location.assign(target);
    };
  });
}
