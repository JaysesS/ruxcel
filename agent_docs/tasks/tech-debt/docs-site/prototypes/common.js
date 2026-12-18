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
const logo = `<svg class="logo" aria-hidden="true" viewBox="0 0 32 32" fill="currentColor"><path d="M1 9 16 1l15 8-15 8Z M1 13l15 8 15-8v5l-15 8-15-8Z M1 21l15 8 15-8v3l-15 8-15-8Z"/></svg>`;
const page = document.body.className;
const combined = page === 'hybrid' || new URLSearchParams(location.search).has('hybrid');
const pages = {guide: "Guides", trace: "Walkthrough", compare: "Compare"};
if ($("#site-header")) {
  $("#site-header").innerHTML = `<div class="top">
    <a class="brand" href="guide.html">${logo}Ruxcel</a>
    <nav aria-label="Documentation">${Object.entries(pages).map(([id,title]) =>
      `<a href="${id}.html" ${(page === 'hybrid' ? 'guide' : page) === id ? 'aria-current="page"' : ''}>${title}</a>`).join('')}</nav>
    <a class="designs" href="index.html" aria-label="View all designs">${icon("grid")}<span>Designs</span></a>
  </div>`;
}
if (combined) {
  document.body.classList.add('dark');
  for (const link of document.querySelectorAll('a[href]')) {
    const target = link.getAttribute('href');
    if (target.startsWith('guide.html')) link.setAttribute('href',target.replace('guide.html','hybrid.html'));
    if (target === 'trace.html' || target === 'compare.html') link.search = '?hybrid';
  }
}
document.querySelectorAll("[data-icon]").forEach(el => el.innerHTML = icon(el.dataset.icon));

const matrix = (units = 24) => [["Region", "Units", "Sales"], ["North", units, 480], ["West", 18, 360], ["East", 32, 640]];
const rowsCode = (units = 24) => "rows = [\n" + matrix(units).map(row =>
  "    [" + row.map(value => JSON.stringify(value)).join(", ") + "],").join("\n") + "\n]";
const setupCode = 'from ruxcel import Workbook\n\nbook = Workbook.new()\nsheet = book.add_worksheet("Sales")';
const writeCode = 'sheet.write_matrix("A1", rows)';
const saveCode = 'book.save("sales.xlsx")';
const createCode = [setupCode, rowsCode(), writeCode, saveCode].join("\n");
function highlight(line) {
  return line.replace(/"[^"]*"|#[^\n]*|\b(?:from|import|in|for|as)\b|\b\d+\b|\b\w+(?=\()/g, word => {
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
function sheetTable(units, interactive = false) {
  const head = ['A','B','C'];
  return `<table class="worksheet" aria-label="Sales worksheet"><thead><tr><th></th>
    ${head.map(h=>`<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>
    ${matrix(units).map((row, i)=>`<tr><th scope="row">${i+1}</th>${row.map((v,j) => {
      const address = head[j] + (i+1);
      const content = interactive ? `<button data-cell="${address}" aria-label="${address}, ${v}">${v}</button>` : v;
      return `<td class="${typeof v}" data-address="${address}">${content}</td>`;
    }).join('')}</tr>`).join('')}</tbody></table>`;
}
function selectButton(container, index) {
  container.querySelectorAll('button').forEach((el,i) => el.setAttribute('aria-pressed',i===index));
  container.style.setProperty('--pos',index);
}
