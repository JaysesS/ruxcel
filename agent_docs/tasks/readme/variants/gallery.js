const gallery = document.getElementById('gallery');
const cards = gallery.querySelector('.cards');
const single = document.getElementById('single');
const article = single.querySelector('article');
const theme = document.getElementById('theme');
const device = document.getElementById('device');
const icon = name => '<svg class="icon" aria-hidden="true"><use href="#'+name+'"/></svg>';
const variants = {A:'Обложка',B:'Минимализм',C:'Код и лист'};

for (const [id,label] of Object.entries(variants)) {
  const card = document.createElement('a');
  card.className = 'card';
  card.href = '#'+id;
  card.innerHTML = '<div class="card-head"><b>'+id+'</b><h2>'+label+'</h2><span class="arrow">'+icon('arrow')+'</span></div>'+
    '<div class="thumb" aria-hidden="true" inert><div class="markdown" lang="en"></div></div>';
  const preview = card.querySelector('.markdown');
  preview.append(document.getElementById('doc-'+id).content.cloneNode(true));
  for (const element of preview.querySelectorAll('a,[id]')) {
    if (element.matches('a')) {
      const text = document.createElement('span');
      text.className = 'link';
      text.append(...element.childNodes);
      element.replaceWith(text);
    } else element.removeAttribute('id');
  }
  cards.append(card);
}
new ResizeObserver(entries=>{
  const scale=entries[0].contentRect.width/840;
  for (const preview of cards.querySelectorAll('.markdown')) preview.style.transform='scale('+scale+')';
}).observe(cards.querySelector('.thumb'));

function updateTheme() {
  const dark = document.documentElement.dataset.theme==='dark';
  theme.innerHTML=icon(dark?'sun':'moon');
  theme.title = dark?'Светлая тема':'Тёмная тема';
  theme.setAttribute('aria-label',theme.title);
}
theme.onclick=()=>{
  const root=document.documentElement;
  root.dataset.theme=root.dataset.theme==='dark'?'light':'dark';
  updateTheme();
};
function updateDevice() {
  const narrow=single.classList.contains('mobile');
  const label=narrow?'На компьютере':'На телефоне';
  device.innerHTML=icon(narrow?'screen':'phone')+'<span class="device-label">'+label+'</span>';
  device.title=label;
  device.setAttribute('aria-label',label);
}
device.onclick=()=>{
  single.classList.toggle('mobile');
  updateDevice();
};

function withCopy(pre) {
  const box=document.createElement('div');
  box.className='code';
  pre.replaceWith(box);
  const copy=document.createElement('button');
  copy.className='copy';
  copy.innerHTML=icon('copy');
  copy.title='Скопировать код';
  copy.setAttribute('aria-label',copy.title);
  copy.onclick=async()=>{
    try {
      await navigator.clipboard.writeText(pre.textContent);
      copy.innerHTML=icon('check');
      copy.title='Скопировано';
    } catch {
      const range=document.createRange();
      range.selectNodeContents(pre);
      getSelection().removeAllRanges();
      getSelection().addRange(range);
      copy.title='Код выделен. Нажмите Ctrl / ⌘ C';
    }
    copy.setAttribute('aria-label',copy.title);
    setTimeout(()=>{
      copy.innerHTML=icon('copy');
      copy.title='Скопировать код';
      copy.setAttribute('aria-label',copy.title);
    },2200);
  };
  box.append(pre,copy);
}

function show() {
  const [key,section]=location.hash.slice(1).split('/');
  const id=Object.hasOwn(variants,key)?key:'all';
  const all=id==='all';
  document.querySelectorAll('nav a').forEach(link=>{
    if (link.hash==='#'+id) link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  });
  document.title=(all?'Варианты README':id+' · '+variants[id])+' · Ruxcel';
  gallery.hidden=!all;
  single.hidden=all;
  if (!all && article.dataset.view!==id) {
    document.getElementById('raw').href=id+'.md';
    article.dataset.view=id;
    article.replaceChildren(document.getElementById('doc-'+id).content.cloneNode(true));
    for (const link of article.querySelectorAll('a[href^="#user-content-"]')) {
      if (!link.textContent) link.remove();
      else link.href='#'+id+'/'+link.hash.slice('#user-content-'.length);
    }
    for (const pre of article.querySelectorAll('pre')) withCopy(pre);
  }
  const target=section && !all && document.getElementById('user-content-'+section);
  if (target) target.scrollIntoView();
  else window.scrollTo(0,0);
}
updateDevice();
updateTheme();
window.addEventListener('hashchange',show);
show();
