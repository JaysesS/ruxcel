// The server renders every accepted measurement and any omissions as text.
if(document.querySelector("#w1")) {
const main = $('#overview');
const points = JSON.parse($('#w1').textContent);
const bench = {profile:3, size:1, metric:0, pair:0};
const peers = ['openpyxl','XlsxWriter'];
const libraries = ['Ruxcel','openpyxl'];
const dataProfiles = ['Numbers','Repeated text','Unique text','Mixed data'];
const rowCounts = [10,100];
const profiles = ['numbers','repeated','unique','mixed'];

function point(k) {
  return points.find(p=>p.peer===peers[bench.pair].toLowerCase() &&
    p.profile===profiles[bench.profile] && p.rows===rowCounts[k]*1000);
}
function values(metric,k=bench.size) {
  const entry=point(k);
  return libraries.map((_,i)=>entry.series[i]?.numbers[metric] ?? null);
}
const measures = [
  {name:'Export time', short:'Time', icon:'timer', unit:'s', note:'Median elapsed time'},
  {name:'Peak memory', short:'Memory', icon:'memory', unit:'MiB', note:'Peak resident memory'},
  {name:'XLSX size', short:'File size', icon:'file', unit:'MiB', note:'Final archive size'}
];
function amount(value,metric) {
  if(value===null) return 'Unavailable';
  return value.toLocaleString('en-US',{minimumFractionDigits:[3,1,2][metric],maximumFractionDigits:3})+' '+measures[metric].unit;
}
function axisLimit(max) {
  if(!max) return 1;
  const scale=10**Math.floor(Math.log10(max));
  return Number((Math.ceil(max/scale*2)*scale/2).toFixed(2));
}
const libraryLabel = i=>`<span class="library lib-${i*(bench.pair+1)}"><i aria-hidden="true"></i>${libraries[i]}</span>`;
function toggleGroup(field,title,labels) {
  return `<div class="bench-choice" role="group" aria-label="${title}" data-field="${field}">
      ${labels.map((label,i)=>`<button aria-pressed="${bench[field]===i}">${label}</button>`).join('')}
    </div>`;
}
function benchmarks() {
  main.innerHTML=`
    <section aria-labelledby="overview-title">
      <div class="bench-heading">
        <h2 id="overview-title">Overview</h2>
        <label>Pair<select id="pair">${peers.map(name=>`<option>${name}</option>`).join('')}</select></label>
        <label>Cell values<select id="profile">${dataProfiles.map((name,i)=>`<option ${i===bench.profile?'selected':''}>${name}</option>`).join('')}</select></label>
        <div class="bench-rows"><span>Rows</span>${toggleGroup('size','Number of rows',rowCounts.map(n=>n+'k'))}</div>
      </div>
      <div class="bench-grid">${measures.map(({name,icon:mark,note})=>`
        <section class="measure">
          <h3>${icon(mark)}${name}</h3><p>${note}</p>
          ${libraries.map((_,i)=>`<div class="measure-row">
            <div>${libraryLabel(i)}<strong></strong></div>
            <div class="b-track lib-${i*(bench.pair+1)}" aria-hidden="true"><div></div></div>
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
    <div id="timing-ranges" aria-live="polite"></div>`;
  $('#pair').onchange=e=>{
    bench.pair=e.target.selectedIndex;
    libraries[1]=peers[bench.pair];
    scalingChart();
  };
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
      row.querySelector('.library').outerHTML=libraryLabel(i);
      row.querySelector('.b-track').className='b-track lib-'+i*(bench.pair+1);
      row.querySelector('.b-track').hidden=data[i]===null;
      row.querySelector('strong').textContent=amount(data[i],m);
      row.querySelector('.b-track>div').style.width=data[i]===null ? "" : 100*data[i]/limit+"%";
    });
    card.querySelector('.scale').hidden=data.every(v=>v===null);
    card.querySelector('.scale span:nth-child(2)').textContent=limit/2;
    card.querySelector('.scale span:last-child').textContent=limit+' '+measures[m].unit;
  });
  const current=point(bench.size);
  $('#timing-ranges').innerHTML=current.reason ? `<p>${current.reason}</p>` :
    `<h3>Timing ranges · ${rowCounts[bench.size]}k rows</h3>
    <div><strong>${dataProfiles[bench.profile]}</strong>${current.series.map((s,i)=>
      `<span>${libraries[i]} · ${s.mode} <code>${s.lo.toFixed(3)}–${s.hi.toFixed(3)} s</code></span>`).join('')}</div>`;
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
  const series=libraries.map((_,i)=>rowCounts.map((_,k)=>values(metric,k)[i]));
  const limit=axisLimit(Math.max(...series.flat()));
  const empty=series.flat().every(v=>v===null);
  const y=v=>(1-v/limit)*100;
  $('#scaling-chart').innerHTML=`<div class="growth">
    <section>
      <h3>${measures[metric].name} by row count <small>(${measures[metric].unit})</small></h3>
      <div class="plot" role="slider" tabindex="0" aria-label="${measures[metric].name} by worksheet rows" aria-valuemin="10000" aria-valuemax="100000">
        ${(empty?[]:[0,1,2,3,4]).map(t=>`<div aria-hidden="true" class="grid-line" style="bottom:${t*25}%"><span>${+(limit*t/4).toFixed(2)}</span></div>`).join('')}
        <div class="crosshair"></div>
        <svg viewBox="0 0 1000 300" preserveAspectRatio="none" aria-hidden="true">
          ${series.map((run,i)=>run.includes(null) ? "" : `<polyline class="lib-${i*(bench.pair+1)}" points="${run.map((v,k)=>rowPosition(k)*10+','+y(v)*3).join(' ')}" vector-effect="non-scaling-stroke" />`).join('')}
        </svg>
        ${rowCounts.map((rows,k)=>`<span class="x-tick" style="left:${rowPosition(k)}%" aria-hidden="true">${rows}k</span>
          ${series.map((run,i)=>run[k]===null ? "" : `<i class="point lib-${i*(bench.pair+1)}" style="top:${y(run[k])}%;left:${rowPosition(k)}%" data-at="${k}"></i>`).join('')}`).join('')}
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

benchmarks();
document.querySelector('.bench-method').open=false;
}
