const main = $('#content');
const linkTo = (href,label,kind='text-link',symbol='right') =>
  `<a class="${kind}" href="#${href}">${label}${icon(symbol)}</a>`;
const kicker = (symbol,text) => `<div class="label kicker">${icon(symbol)}${text}</div>`;
const heading = (section,title,description,symbol='book') =>
  `<div class="heading">${kicker(symbol,section)}<h1>${title}<span>.</span></h1><p>${description}</p></div>`;
const stack = (reports=24) => $('#workbook-art').innerHTML.replace('>24</text>', '>'+reports+'</text>');
const keys = Object.keys;
const escapeText = text => text.replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
const getKey = (object,name,fallback) => Object.hasOwn(object,name) ? name : fallback;
const snippet = (id, name, source) => {
  const box = document.getElementById(id);
  codePanel(box,name,source);
  if (box.dataset.preview) linkPreview(box,box.dataset.preview);
};
const split = (code, kind) => `<div class="split"><section id="${code}" class="snippet" data-preview="${kind}"></section>${sheetView(kind)}</div>`;
const tile = (route,symbol,title,description) => `<a class="tile" href="#${route}">
  <div>${icon(symbol)}${icon('right')}</div><h2>${title}</h2><p>${description}</p></a>`;
const apiLinks = list => `<div class="related"><h2>API Reference</h2>${list.map(item =>
  linkTo('api/'+item.replace('.','/'),item,'row-link','next')).join('')}</div>`;

function home() {
  main.innerHTML=`<div class="welcome">
    <div>${kicker('layers','Ruxcel for Python')}
      <h1>Excel files, <br><span>from Python.</span></h1>
      <p>Create, read and edit XLSX workbooks. See your Python code and the resulting worksheet side by side.</p>
      <div class="buttons">${linkTo('start','Get started','primary')}${linkTo('benchmarks','Benchmarks','secondary','chart')}</div>
    </div>
    <div class="drawing" aria-hidden="true">${stack()}</div>
  </div>
  <div class="home-sample">
    <div class="section-title"><h2>Write your first bug report</h2>${linkTo('guide/create','Open guide')}</div>
    ${split('sample','create')}
  </div>
  <div class="tiles">
    ${tile('guide/pandas','grid','Data integrations','Export frames and numeric buffers to a worksheet.')}
    ${tile('api/Workbook','code','API Reference','Look up a signature, return type or exception.')}
  </div>`;
  snippet('sample','create.py',reportCode);
}
function sideGroup(title,items,current) {
  return `<h2 class="label">${title}</h2>${items.map(([id,label,symbol])=>
    `<a href="#${id}" ${id===current?'aria-current="page"':''}>${symbol?icon(symbol):''}${label}</a>`).join('')}`;
}
function docs(id,body) {
  const icons = ['sheet','book','edit','layers'];
  const sections = [
    ['Learn', [['start','Getting Started','play']]],
    ['Guides',[...keys(guides).map((k,i)=>['guide/'+k,['Create','Read','Edit','Templates'][i],icons[i]]),['guide/examples','More examples','code']]],
    ['Integrations', keys(integration).map(k=>['guide/'+k,integration[k][0]])]
  ];
  main.innerHTML=`<div class="docs"><aside>${sections.map(([title,items])=>sideGroup(title,items,id)).join('')}</aside>
    <article><label class="mobile-select">Browse guides<select>${sections.map(([title,items])=>
      `<optgroup label="${title}">${items.map(([url,label])=>`<option value="${url}" ${id===url?'selected':''}>${label}</option>`).join('')}</optgroup>`).join('')}</select></label>${body}</article></div>`;
  $('.mobile-select select').onchange=e=>location.hash=e.target.value;
}
function start() {
  docs('start',heading('Getting Started','Your first XLSX','Install the Python package, run a small script and check the saved workbook. Allow about five minutes.','play')+
    `<h2 class="step"><b>1</b>Install Ruxcel</h2><div class="snippet" id="install"></div>
     <h2 class="step"><b>2</b>Save a bug report</h2><p>Run the script in a writable directory. It creates <code>bugs.xlsx</code> in that directory.</p>
     ${split('first','create')}
     <h2 class="step"><b>3</b>Check the result</h2><p>Open the Bugs sheet. B2 shows 24 reports for “Off by one”. A3 reads “CSS gremlin”. Keep this file for the reading and editing examples.</p>
     <div class="buttons">${linkTo('guide/create','Open the guide','primary')}</div>`);
  snippet('install','Terminal','python -m pip install ruxcel');
  snippet('first','create.py',reportCode);
}
function examples(selected) {
  docs('guide/examples',heading('Guides','More examples','Copy a complete Ruxcel script for each task. Each example starts with an empty workbook.','code')+
    Object.entries(moreExamples).map(([id,[label,info,method]])=>
      `<details class="example-detail" id="example-${id}" ${selected===id?'open':''}><summary>${label}</summary><p>${info}</p>
        <div class="snippet" id="script-${id}"></div>${linkTo('api/'+method.replace('.','/'),method)}</details>`).join(''));
  for(const [id,[,,,code]] of Object.entries(moreExamples)) snippet('script-'+id,id+'.py',code);
  if(Object.hasOwn(moreExamples,selected)) document.getElementById('example-'+selected).scrollIntoView();
}
function guide(id) {
  const input = integration[id];
  const existing = ['read','edit'].includes(id);
  const buffer = ['numpy','buffer'].includes(id);
  const label = input ? 'Export from '+input[0] : guides[id][0];
  const info = input ? input[2] : guides[id][1];
  const code = input ? exportExample(id) : guideScripts[id];
  const api = input ? [buffer?'Worksheet.write_matrix':'Worksheet.write_dataframe','Workbook.save'] : guides[id].slice(2);
  const result = input ? buffer ? 'Six numbers fill B2:C4 without a header row.' : 'The first row contains the column names. Nobody counted the coffees for “CSS gremlin”, so C3 is blank.'
    : {create:'All four rows are written in one call. The top-left cell is A1.',read:'The script prints 24.0 and “CSS gremlin”. Cell.number returns a float. Cell.value returns text.',
      edit:'B2 now shows 25 in revised.xlsx. The original bugs.xlsx still shows 24.',templates:'The two placeholders become “Off by one” and 24. Render the template again with a different context to reuse the layout.'}[id];
  const next = {
    create:['guide/read','Read the workbook'],
    read:['guide/edit','Edit the workbook'],
    edit:['guide/templates','Render a template']
  }[id];
  docs('guide/'+id, `<div class="guide-head">${heading(input?'Guides / Integrations':'Python guides',label,info)}${stack(id==='edit'?25:24)}</div>
    ${existing?'<p class="notice">First run <a href="#guide/create">Create a workbook</a> and keep bugs.xlsx in the same folder.</p>':''}
    ${input?'<section class="snippet" id="install"></section>':''}
    ${split('recipe',id)}
    <div class="under"><p>${result}</p>
      ${id==='templates'?linkTo('api/Template','Template API','secondary'):''}
    </div>${apiLinks(api)}
    ${next ? `<div class="buttons">${linkTo(...next)}</div>` : ''}`);
  if(input) snippet('install','Terminal','python -m pip install '+input[1]);
  snippet('recipe',id+'.py',code);
}

const classes = ['Workbook','Worksheet','Cell','Template','ReadWorkbook',...keys(reference).filter(x=>!['Workbook','Worksheet','Cell','Template','ReadWorkbook'].includes(x)).sort()];
function api(type,member) {
  type=getKey(reference,type,'Workbook');
  const {summary,members}=reference[type];
  main.innerHTML=`<div class="docs">
    <aside>${sideGroup('API Reference',classes.map(name=>['api/'+name,name]),'api/'+type)}</aside>
    <article>
      <label class="mobile-select">API Reference<select>${classes.map(name=>`<option ${name===type?'selected':''}>${name}</option>`).join('')}</select></label>
      ${heading('API Reference',type,escapeText(summary),'code')}
      <p class="meta">Python · ruxcel 0.1.0 · ${keys(members).length} entries</p>
      <div class="reference">${Object.entries(members).map(([name,overloads])=>{
        const title=type===name ? type+'(…)' : type+'.'+name;
        return `<details id="ref-${name}" ${member===name?'open':''}>
          <summary><code>${title}</code>${overloads.length>1?`<small>${overloads.length} signatures</small>`:''}</summary>
          ${overloads.map(([signature,doc])=>`<div class="signature">${escapeText(signature)}</div>${doc?`<p>${escapeText(doc)}</p>`:''}`).join('')}
        </details>`;
      }).join('')}</div>
    </article></div>`;
  $('.mobile-select select').onchange=e=>location.hash='api/'+e.target.value;
  if(Object.hasOwn(members,member)) document.getElementById('ref-'+member).scrollIntoView({block:'start'});
}
const entries=[
  ['Getting Started','start','Start','install pip first xlsx'],
  ...Object.entries(guides).map(([id,[label,...keywords]])=>[label,'guide/'+id,'Guides',keywords.join(' ')]),
  ...Object.entries(integration).map(([id,[label]])=>[label,'guide/'+id,'Integrations','export dataframe buffer matrix']),
  ['Benchmarks','benchmarks','Benchmarks','performance export time peak memory file size'],
  ...Object.entries(moreExamples).map(([id,[label,,keyword]])=>[label,'guide/examples/'+id,'Guides',keyword]),
  ...classes.flatMap(type=>[[type,'api/'+type,'API Reference'],...keys(reference[type].members).map(name=>[type+'.'+name,'api/'+type+'/'+name,'API Reference'])])
];
const finder=$('dialog');
const query=$('dialog input');
function search() {
  const q=query.value.trim().toLowerCase();
  const matches=entries.filter(([label,,,keywords])=>(label+' '+(keywords||'')).toLowerCase().includes(q));
  if(q) matches.sort((a,b)=>Number(b[0].toLowerCase().includes(q))-Number(a[0].toLowerCase().includes(q)));
  $('#results').innerHTML=matches.map(([label,route,section])=>`<a href="#${route}"><span>${label}</span><small>${section}</small></a>`).join('') || '<p>No matching pages. Try “write_matrix”.</p>';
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
  if(e.key==='/'&&!finder.open&&!e.metaKey&&!e.ctrlKey&&!e.altKey) {e.preventDefault();$('#search').click();}
  if(e.key==='Escape'&&!finder.open&&$('#sections').classList.contains('open')) {toggleMenu(false);menu.focus();}
});
$('.brand').insertAdjacentHTML('afterbegin',logo);
$('header').addEventListener('click',e=>{if(e.target.closest('a'))toggleMenu(false);});
$('.skip').onclick=e=>{e.preventDefault();main.focus();};

function render() {
  if(location.hash==='#walk') history.replaceState(null,'','#guide/create');
  const [route,id,other]=location.hash.slice(1).split('/');
  document.querySelectorAll('#sections a').forEach(el=>{
    if(el.hash.slice(1).split('/')[0]===route) el.setAttribute('aria-current','page');
    else el.removeAttribute('aria-current');
  });
  window.scrollTo(0,0);
  main.dataset.route=route||'home';
  switch(route) {
    case 'start': start();break;
    case 'guide': id==='examples'?examples(other):guide(getKey({...guides,...integration},id,'create')); break;
    case 'api': api(id,other);break;
    case 'benchmarks': benchmarks();break;
    default: home();
  }
  document.title=main.querySelector('h1').textContent.replace(/\.$/,'')+' · Ruxcel';
  main.focus({preventScroll:true});
}
window.addEventListener('hashchange',render);
render();
