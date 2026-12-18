// Local prototype only. Overview and Scaling share fictional data.
Object.assign(icons, {
  chart:'<path d="M3 3v18h18M8 16v-5m5 5V5m5 11V8"/>',
  timer:'<circle cx="12" cy="14" r="8"/><path d="M10 2h4m-2 4V2m6 6 2-2m-8 8 3-4"/>',
  memory:'<rect x="5" y="5" width="14" height="14" rx="2"/><path d="M9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3M9 9h6v6H9z"/>'
});
const bench = {profile:3, size:4, metric:0};
const libraries = ['Ruxcel','openpyxl','XlsxWriter'];
const dataProfiles = ['Numbers','Repeated text','Unique text','Mixed data'];
const rowCounts = [10,25,50,75,100];
const measures = [
  {name:'Export time', short:'Time', icon:'timer', unit:'s', note:'Median elapsed time'},
  {name:'Peak memory', short:'Memory', icon:'memory', unit:'MiB', note:'Peak resident memory'},
  {name:'XLSX size', short:'File size', icon:'file', unit:'MiB', note:'Final archive size'}
];
// Each profile has one series per writer, ordered by row count.
// Fields are export seconds, peak MiB, archive MiB.
const sampleRuns = [
  [
    [[.29,1.05,1.87,2.81,3.54],[45,72,102,148,185],[1.3,3.4,6.6,9.7,12.9]],
    [[.83,2.20,4.87,7.77,11.90],[99,213,402,598,824],[1.2,3.1,6.1,9.0,12.0]],
    [[.56,1.46,3.16,4.77,6.23],[59,98,164,258,330],[1.4,3.5,6.9,10.1,13.4]]
  ],[
    [[.46,1.23,2.43,3.85,5.21],[49,85,134,182,251],[.95,2.3,4.5,6.9,9.1]],
    [[1.14,3.52,6.05,10.03,14.61],[104,231,492,770,1092],[1.1,2.7,5.5,8.4,11.6]],
    [[.52,1.16,2.21,3.61,4.42],[38,61,97,128,165],[.8,1.9,3.7,5.6,7.4]]
  ],[
    [[.81,1.93,4.41,6.37,8.53],[68,129,286,419,598],[2.8,6.8,13.7,20.6,27.2]],
    [[1.76,4.12,8.95,14.60,20.46],[129,285,603,900,1380],[2.5,6.2,12.7,18.9,25.1]],
    [[.98,2.71,5.65,8.86,13.04],[83,189,397,705,970],[3.1,7.8,15.4,23.1,30.9]]
  ],[
    [[.58,1.45,3.18,4.50,6.28],[54,88,157,254,348],[1.9,4.7,9.1,13.7,18.2]],
    [[1.33,3.65,7.51,12.94,18.74],[121,257,518,849,1176],[1.7,4.2,8.2,12.4,16.3]],
    [[.81,2.39,4.83,7.25,10.86],[48,79,142,201,267],[2.1,5.1,10.3,15.3,20.4]]
  ]
];
function values(metric) {
  return sampleRuns[bench.profile].map(series=>series[metric][bench.size]);
}
function amount(value,metric) {
  return value.toLocaleString('en-US',{minimumFractionDigits:[2,0,1][metric],maximumFractionDigits:2})+' '+measures[metric].unit;
}
function axisLimit(max) {
  const scale=10**Math.floor(Math.log10(max));
  return Number((Math.ceil(max/scale*2)*scale/2).toFixed(2));
}
const libraryLabel = i=>`<span class="library lib-${i}"><i aria-hidden="true"></i>${libraries[i]}</span>`;
function toggleGroup(field,title,labels) {
  return `<div class="bench-choice" role="group" aria-label="${title}" data-field="${field}">
      ${labels.map((label,i)=>`<button aria-pressed="${bench[field]===i}">${label}</button>`).join('')}
    </div>`;
}
function benchmarks() {
  main.innerHTML=`<div class="bench-page">
    <div class="bench-eyebrow">${kicker('chart','XLSX export')}<span>Fictional data</span></div>
    <h1>Benchmarks<span>.</span></h1>
    <p class="bench-intro">Compare three libraries exporting a 20-column Python matrix to an XLSX file in memory.</p>
    <section aria-labelledby="overview-title">
      <div class="bench-heading">
        <h2 id="overview-title">Overview</h2>
        <label>Cell values<select id="profile">${dataProfiles.map((name,i)=>`<option ${i===bench.profile?'selected':''}>${name}</option>`).join('')}</select></label>
        <div class="bench-rows"><span>Rows</span>${toggleGroup('size','Number of rows',rowCounts.map(n=>n+'k'))}</div>
      </div>
      <div class="bench-grid">${measures.map(({name,icon:mark,note})=>`
        <section class="measure">
          <h3>${icon(mark)}${name}</h3><p>${note}</p>
          ${libraries.map((_,i)=>`<div class="measure-row">
            <div>${libraryLabel(i)}<strong></strong></div>
            <div class="b-track lib-${i}" aria-hidden="true"><div></div></div>
          </div>`).join('')}
          <div class="scale" aria-hidden="true"><span>0</span><span></span><span></span></div>
        </section>`).join('')}
      </div>
    </section>
    <section aria-labelledby="scaling-title">
      <div class="bench-heading">
        <h2 id="scaling-title">Scaling</h2>
        ${toggleGroup('metric','Scaling metric',measures.map(m=>m.short))}
      </div>
      <div id="scaling-chart"></div>
    </section>
    <p class="bench-note">All numbers are made up to preview the charts. No library was timed.</p>
    <details class="bench-method"><summary>${icon('book')}How to read these benchmarks</summary>
      <p>The workload starts with a Python matrix and ends with a complete XLSX archive in memory. It includes workbook creation, writing and compression. Generating the input and verifying the output happen outside the timer.</p>
      <p>Time is the median in seconds. Peak memory is the highest resident memory usage. File size measures the compressed XLSX. Both sizes use MiB. Lower values mean less time, memory or space for this particular task.</p>
      <div id="timing-ranges"></div>
      <p>A published report would include the tested versions, machine, run settings, validation results and raw samples.</p>
    </details>
  </div>`;
  $('#profile').onchange=e=>{
    bench.profile=e.target.selectedIndex;
    scalingChart();
  };
  const metricGroup=$('[data-field=metric]');
  metricGroup.querySelectorAll('button').forEach((button,i)=>button.onclick=()=>{
    if(bench.metric===i) return;
    bench.metric=i;
    selectButton(metricGroup,i);
    scalingChart();
  });
  document.querySelectorAll('[data-field=size] button').forEach((button,i)=>button.onclick=()=>selectSize(i));
  scalingChart();
}

function updateOverview() {
  main.querySelectorAll('.measure').forEach((card,m)=>{
    const data=values(m);
    const limit=axisLimit(Math.max(...data));
    card.querySelectorAll('.measure-row').forEach((row,i)=>{
      row.querySelector('strong').textContent=amount(data[i],m);
      row.querySelector('.b-track>div').style.width=100*data[i]/limit+'%';
    });
    card.querySelector('.scale span:nth-child(2)').textContent=limit/2;
    card.querySelector('.scale span:last-child').textContent=limit+' '+measures[m].unit;
  });
  $('#timing-ranges').innerHTML=`<h3>Example timing ranges · ${rowCounts[bench.size]}k rows</h3>
    <div><strong>${dataProfiles[bench.profile]}</strong>${values(0).map((v,i)=>
      `<span>${libraries[i]} <code>${(v*.94).toFixed(2)}–${(v*1.08).toFixed(2)} s</code></span>`).join('')}</div>`;
}

const rowPosition=i=>(rowCounts[i]-rowCounts[0])/(rowCounts.at(-1)-rowCounts[0])*100;

function selectSize(index) {
  const plot=$('.plot');
  bench.size=Math.max(0,Math.min(index,rowCounts.length-1));
  const total=rowCounts[bench.size]*1000;
  plot.setAttribute('aria-valuenow',total);
  const readings=values(bench.metric);
  plot.setAttribute('aria-valuetext',total.toLocaleString('en-US')+' rows, '+readings.map((n,i)=>libraries[i]+' '+amount(n,bench.metric)).join(', '));
  plot.style.setProperty('--at',rowPosition(bench.size)+'%');
  plot.querySelectorAll('.point').forEach(el=>el.classList.toggle('selected',+el.dataset.at===bench.size));
  plot.querySelectorAll('.x-tick').forEach((el,k)=>el.classList.toggle('selected',k===bench.size));
  $('#row-total').textContent=total.toLocaleString('en-US')+' rows';
  $('#point-values').innerHTML=readings.map((n,i)=>`<div>${libraryLabel(i)}<strong>${amount(n,bench.metric)}</strong></div>`).join('');
  selectButton($('[data-field=size]'),bench.size);
  updateOverview();
}

function scalingChart() {
  const {profile,metric}=bench;
  const series=sampleRuns[profile].map(lib=>lib[metric]);
  const limit=axisLimit(Math.max(...series.flat()));
  const y=v=>(1-v/limit)*100;
  $('#scaling-chart').innerHTML=`<div class="growth">
    <section>
      <h3>${measures[metric].name} by row count <small>(${measures[metric].unit})</small></h3>
      <div class="plot" role="slider" tabindex="0" aria-label="${measures[metric].name} by worksheet rows" aria-valuemin="10000" aria-valuemax="100000">
        ${[0,1,2,3,4].map(t=>`<div aria-hidden="true" class="grid-line" style="bottom:${t*25}%"><span>${+(limit*t/4).toFixed(2)}</span></div>`).join('')}
        <div class="crosshair"></div>
        <svg viewBox="0 0 1000 300" preserveAspectRatio="none" aria-hidden="true">
          ${series.map((run,i)=>`<polyline class="lib-${i}" points="${run.map((v,k)=>rowPosition(k)*10+','+y(v)*3).join(' ')}" vector-effect="non-scaling-stroke" />`).join('')}
        </svg>
        ${rowCounts.map((rows,k)=>`<span class="x-tick" style="left:${rowPosition(k)}%" aria-hidden="true">${rows}k</span>
          ${series.map((run,i)=>`<i class="point lib-${i}" style="top:${y(run[k])}%;left:${rowPosition(k)}%" data-at="${k}"></i>`).join('')}`).join('')}
      </div>
    </section>
    <div class="readout"><div class="label">${dataProfiles[profile]} · 20 columns</div>
      <h3 id="row-total"></h3><div id="point-values"></div>
      <p>Click or drag on the chart, or use the arrow keys to update the overview.</p>
    </div>
  </div>`;
  const plot=$('.plot');
  function selectAt(e) {
    const rect=plot.getBoundingClientRect();
    const pos=(e.clientX-rect.left)/rect.width*100;
    const distances=rowCounts.map((_,k)=>Math.abs(pos-rowPosition(k)));
    const nearest=distances.indexOf(Math.min(...distances));
    if(nearest!==bench.size) selectSize(nearest);
  }
  plot.onpointerdown=e=>{plot.setPointerCapture(e.pointerId);selectAt(e);};
  plot.onpointermove=e=>{if(plot.hasPointerCapture(e.pointerId)) selectAt(e);};
  plot.onkeydown=e=>{
    const change={ArrowRight:1,ArrowUp:1,ArrowLeft:-1,ArrowDown:-1,Home:-5,End:5}[e.key];
    if(change) {e.preventDefault();selectSize(bench.size+change);}
  };
  selectSize(bench.size);
}
