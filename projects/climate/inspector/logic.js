'use strict';
const $ = id => document.getElementById(id);
const db = JSON.parse($('db').textContent);
$('db').remove();
const all = db.rows.slice(0, db.count);
const controls = db.rows.slice(db.count);
const keys = new Map();
const dt = c=>`${c.id}/${c.d}/${c.t}`;
const fmt = v => v==null ? '—' : v.toLocaleString('en-US');
const diff = v=>v==null?'—':(v>0?'+':'')+fmt(v);
const label = t=>t===6?'6 分钟':'逐小时';
const clock = t=>`${String(Math.floor(t/60)).padStart(2,'0')}:${String(t%60).padStart(2,'0')}`;
const esc = s=>String(s).replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[k]));
const pieceName = {early:'月界前段', late:'月界后段', late_low_only:'仅低值不完整', gap:'逐点有缺测', complete:'完整日摘要'};
const dayCount = rows=>new Set(rows.map(c=>c.id+c.d)).size;
const pointFlags = (c,i)=>c.f[i] || (c.t===6?['0','0','0','0','v']:['0','0']);
const summaryFlag = c=>Boolean(c.h[3]||c.l[3]);
const reached = (v,c)=>v==null?'未知':v>=c.site.th?'达到':'未达到';
const values = a=>a.filter(v=>v!==null);
const other = c=>keys.get(`${c.id}/${c.d}/${66-c.t}`);
const theme = c=>c.changed?'阈值改变':c.m==='late_low_only'?'仅低值不完整':c.same?'两值未变':pieceName[c.m];
for(const c of db.rows){
  c.site=db.sites[c.id];
  c.cut=(c.site.offset+24)%24*60;
  c.n=values(c.x).length;
  c.full=c.x.length===c.n;
  c.max=c.full?Math.max(...c.x):null;
  c.min=c.full?Math.min(...c.x):null;
  c.dh=c.full?c.max-c.h[0]:null;
  c.dl=c.full?c.min-c.l[0]:null;
  c.same=c.full&&!c.dh&&!c.dl;
  c.changed=c.full&&(c.max>=c.site.th)!==(c.h[0]>=c.site.th);
  c.flags=Object.keys(c.f).length;
  c.words=`${c.id} ${c.d} ${c.site.name} ${c.site.state} ${c.d.replaceAll('-','')}`.toLowerCase();
  keys.set(dt(c),c);
}
all.sort((a,b)=>Number(b.changed)-Number(a.changed)||b.d.localeCompare(a.d)||a.id.localeCompare(b.id)||a.t-b.t);
const changes=all.filter(c=>c.changed);
const counts=[
 [new Set(all.map(c=>c.id)).size,'站'],[dayCount(all),'站日'],[all.length,'条记录'],
 [changes.length,`条阈值判断改变（${dayCount(changes)} 站日）`]
];
$('stats').innerHTML=counts.map(([n,s],i)=>`<span class="${i===3?'warm':''}"><b>${fmt(n)}</b>${s}</span>`).join('');
$('year').innerHTML+=[...new Set(all.map(c=>c.d.slice(0,4)))].sort().reverse().map(y=>`<option>${y}</option>`).join('');
const inputs=['q','year','step','piece','flags','change','affected'];
const pageSize=25;
const first=keys.get('8594900/2025-10-31/6')||all[0];
let filtered=[],page=0,current=null,index=0,marker=0,dimensions;
const small=()=>matchMedia('(max-width:815px)').matches;
function showPanel(open) {
  $('mobileFilter').setAttribute('aria-expanded',String(open));
  $('mobileFilter').textContent=(open?'收起筛选与站日列表 ▴':'筛选与站日列表 ▾')+'　'+$('count').textContent;
}
$('mobileFilter').onclick=()=>{
  showPanel($('mobileFilter').getAttribute('aria-expanded')==='false');
  renderList(true);
};
function matches(c,terms) {
  const a=$('change').value, f=$('flags').value;
  return terms.every(s=>c.words.includes(s)) &&
    (!$('step').value||c.t===+$('step').value)&&
    (!$('year').value||c.d.startsWith($('year').value))&&
    (!$('piece').value||c.m===$('piece').value)&&
    (!a||a==='same'&&c.same||a==='high'&&c.dh!==0||a==='low'&&c.dl!==0||a==='both'&&c.dh!==0&&c.dl!==0)&&
    (!f||f==='clear'&&!c.flags&&!summaryFlag(c)||f==='point'&&c.flags||f==='summary'&&summaryFlag(c));
}
function applyFilters(preferred=current) {
  const terms=$('q').value.trim().toLowerCase().split(/\s+/);
  const matchesAll=all.filter(c=>matches(c,terms));
  const hit=matchesAll.filter(c=>c.changed);
  $('totalAffected').textContent=`${fmt(hit.length)} 条`;
  filtered=$('affected').checked?hit:matchesAll;
  $('count').textContent=`${fmt(filtered.length)} 条 · ${fmt(dayCount(filtered))} 站日`;
  $('exportFiltered').disabled=!filtered.length;
  showPanel($('mobileFilter').getAttribute('aria-expanded')==='true');
  select(filtered.includes(preferred)?preferred:filtered[0]);
}
function clearFilters() {
  for(const id of inputs) if(id!=='affected') $(id).value='';
  $('affected').checked=false;
}
function renderList(scrollToSelected=false) {
  const size=Math.ceil(filtered.length/pageSize);
  $('pages').textContent=size?`${page+1} / ${size} 页`:'无匹配';
  $('back').disabled=page<=0;
  $('next').disabled=page+1>=size;
  const box=$('results'), start=page*pageSize;
  const saved=box.scrollTop;
  box.innerHTML=filtered.slice(start,start+pageSize).map((c,k)=>`<button data-index="${start+k}" aria-current="${c===current}" title="${esc(c.site.name)} · ${c.id} · ${c.d} · ${label(c.t)}">
    <span class="row"><b>${esc(c.site.name)}</b><small class="${c.changed?'changed':''}">${theme(c)}</small></span>
    <span class="row"><small>${c.id} · ${c.d}</small><small>${label(c.t)}</small></span></button>`).join('') ||
    '<p style="padding:16px">没有匹配记录。请调整筛选条件。</p>';
  const picked=box.querySelector('[aria-current=true]');
  box.scrollTop=scrollToSelected?saved:0;
  if(scrollToSelected&&picked){
    const area=box.getBoundingClientRect(), target=picked.getBoundingClientRect();
    if(target.top<area.top||target.bottom>area.bottom)box.scrollTop+=target.top-area.top-(area.height-target.height)/2;
  }
}
function select(c,focus=false) {
  current=c||null;
  index=filtered.indexOf(c);
  if(index>=0) page=Math.floor(index/pageSize);
  else if(!c)page=0;
  $('detail').hidden=!c;
  $('empty').hidden=!!c;
  $('prevCase').disabled=index<=0;
  $('nextCase').disabled=index<0||index+1>=filtered.length;
  for(const el of controls)$(el.m).setAttribute('aria-pressed',String(c===el));
  renderList(true);
  try{history.replaceState(null,'',location.href.split('#')[0]+(c?'#'+dt(c):''));}catch{}
  if(!c)return;
  renderDetail(c);
  if(focus&&small()){showPanel(false);$('mobileFilter').scrollIntoView({block:'start'})}
}
$('results').onclick=e=>{
  const button=e.target.closest('[data-index]');
  if(button)select(filtered[+button.dataset.index],true);
};
for(const id of inputs)$(id).addEventListener(id==='q'?'input':'change',()=>applyFilters());
$('reset').onclick=$('showAll').onclick=()=>{clearFilters();applyFilters(first)};
$('back').onclick=()=>{page--;renderList()};
$('next').onclick=()=>{page++;renderList()};
$('prevCase').onclick=()=>select(filtered[index-1]);
$('nextCase').onclick=()=>select(filtered[index+1]);
$('controls').hidden=!controls.length;
for(const c of controls)$(c.m).onclick=()=>select(c,true);
$('help').onclick=()=>$('methods').showModal();
$('close').onclick=()=>$('methods').close();
function navigate(c) {
  if(controls.includes(c))select(c,true);
  else if(filtered.includes(c))select(c,true);
  else {
    clearFilters();applyFilters(c);
    if(small())$('detail').scrollIntoView({block:'start'});
  }
}
addEventListener('hashchange',()=>navigate(keys.get(location.hash.slice(1))||first));
function htmlTable(headers, rows){
  return '<thead><tr>'+headers.map(s=>`<th>${s}</th>`).join('')+'</tr></thead><tbody>'+
    rows.map(r=>`<tr>${r.map((s,i)=>`<td data-label="${esc(headers[i])}">${s}</td>`).join('')}</tr>`).join('')+'</tbody>';
}
const link=(url,title)=>`<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(title)} ↗</a>`;
function renderDetail(c) {
  const off=c.site.offset, otherCase=other(c), th=c.site.th, hh=clock(c.cut);
  const status=c.full?`${reached(c.h[0],c)} → ${reached(c.max,c)}`:'全天判断未知';
  $('location').textContent=c.id+'  /  '+c.site.state+(controls.includes(c)?'  /  独立对照':'');
  $('title').textContent=c.site.name;
  $('subtitle').textContent=`${c.d} · 固定 LST（UTC${off>0?'+':''}${off}）· ${pieceName[c.m]}`;
  $('product').innerHTML=[6,60].filter(t=>otherCase||t===c.t).map(t=>
    `<button aria-pressed="${t===c.t}" ${t!==c.t&&!filtered.includes(otherCase)?'title="查看筛选范围外的同站同日产品"':''}>${label(t)}</button>`).join('');
  $('preview').hidden=index>=0||controls.includes(c);
  $('returnToMatch').onclick=()=>select(filtered.includes(otherCase)?otherCase:filtered[0]);
  $('product').onclick=e=>{if(otherCase&&e.target.getAttribute('aria-pressed')==='false')select(otherCase)};
  $('verdict').className=c.changed||!c.full?'warn':'';
  const title=!c.full?'逐点有缺测':c.changed?'阈值判断改变':'阈值判断不变';
  const note=!c.full?`有 ${c.x.length-c.n} 个空值，无法复算全天极值。${status}。`:
    `最高值从摘要的 ${fmt(c.h[0])} 到全天的 ${fmt(c.max)} mm。相对本站阈值 ${fmt(th)} mm，${status}。`;
  $('verdict').innerHTML=`<strong>${title}</strong>${note}`;
  $('quality').textContent=`有效点 ${c.n}/${c.x.length} · ${c.t===6?'有效值均为 v · ':''}${c.flags?'非零旗标 '+c.flags+' 个时刻':'逐点旗标均为零'}`;
  $('peak').textContent=c.full?'最高点':'已测最高';
  $('trough').textContent=c.full?'最低点':'已测最低';
  $('slotCount').textContent=`${c.n} 个有效值 · ${c.x.length-c.n} 个空值`;
  $('comparison').innerHTML=htmlTable(['极值','摘要 mm / LST','完整率','flag','全天 mm / LST','差值 mm'],
    [[c.h,c.max,'最高',c.dh],[c.l,c.min,'最低',c.dl]].map(([stamp,value,name,delta])=>[
      name,`${fmt(stamp[0])}<small>${clock(stamp[1])}</small>`,`${stamp[2]}%`,stamp[3],
      value===null?'未知':`<b>${fmt(value)}</b><small>${clock(c.x.indexOf(value)*c.t)}</small>`,
      `<b class="${delta?'diff':''}">${diff(delta)}</b>`]));
  const k=c.cut/c.t;
  const fit={early:`高、低值均与 ${hh} 前的 ${k} 个时刻吻合。`,
    late:`高、低值均与 ${hh} 起的 ${c.x.length-k} 个时刻吻合。`,
    late_low_only:`最高值与全天吻合。仅最低值的完整率不足，与 ${hh} 起的时段吻合。`,
    complete:'两项完整率均为 100%，极值与全天吻合。',gap:'前段有空值。仅凭摘要完整率无法认定月界异常。'};
  $('fit').textContent=fit[c.m]+(c.same&&c.m!=='complete'?'两项极值恰好均未变。':'');
  $('exportCurrent').hidden=controls.includes(c);
  $('segments').innerHTML=htmlTable(['时段 LST','有效 / 应有','时段占比¹','最高 mm','最低 mm'],
    [[0,k],[k,c.x.length],[0,c.x.length]].map(([i,j])=>{
      const arr=values(c.x.slice(i,j)), full=arr.length===j-i;
      return [`[${clock(i*c.t)}, ${clock(j*c.t)})`,`${arr.length} / ${j-i}`,`${Math.floor(100*(j-i)/c.x.length)}%`,
        full?fmt(Math.max(...arr)):'未知',full?fmt(Math.min(...arr)):'未知'];
    }));
  const times=v=>c.x.map((y,i)=>v===y?clock(c.t*i):null).filter(Boolean).join('、');
  const boundary=off>0?c.d:shift(c,1,true);
  $('segmentNote').textContent=`¹ 按应有时刻数占全天比例向下取整。UTC ${boundary} 00:00 对应本站 ${hh}。`+
    (c.full?`上表全天栏显示第一次取得极值的时刻。所有最高时刻为 ${times(c.max)}，最低时刻为 ${times(c.min)}。`:'缺测时不补值。');
  $('pair').hidden=!otherCase;
  if(otherCase)$('paired').innerHTML=htmlTable(['间隔','摘要高 / 低 mm','全天高 / 低 mm','阈值判断（摘要 → 全天）'],
    [c,otherCase].sort((a,b)=>a.t-b.t).map(d=>[label(d.t)+(d===c?' · 当前':''),
      `${fmt(d.h[0])} / ${fmt(d.l[0])}`,`${fmt(d.max)} / ${fmt(d.min)}`,`${reached(d.h[0],d)} → ${reached(d.max,d)}`]));
  $('points').innerHTML='';
  if($('pointTable').open)renderPoints(c);
  const [summary,grid]=urls(c);
  $('links').innerHTML=[link(summary,'前后各一天的日摘要'),link(grid,'当日逐点 CSV'),
    link('https://tidesandcurrents.noaa.gov/stationhome.html?id='+c.id,'站点资料'),
    link('https://api.tidesandcurrents.noaa.gov/api/prod/responseHelp.html','字段与旗标')].join('');
  $('sources').innerHTML=[[db.sources[c.a],c.a],[db.sources[c.b],c.b],[db.meta,'stations.json.gz']].map(([s,file])=>
    `<p>${link(s.url,file)} · ${esc(s.http_date||'未列日期')}</p><code>${esc(s.sha256)}</code>`).join('')+
    `<p>derived_extrema.csv</p><code>${db.tableHash}</code>`;
  marker=c.x.indexOf(Math.max(...values(c.x)));
  $('cursor').max=c.x.length-1;
  drawChart();
}
function renderPoints(c) {
  $('points').innerHTML=htmlTable(['LST','水位 mm','Sigma mm',...(c.t===6?['I','F','R','L','Quality']:['I','L']),'时段'],
    c.x.map((v,i)=>[`<button class="link" data-slot="${i}">${clock(i*c.t)}</button>`,v===null?'缺测':fmt(v),
      fmt(c.s[i]),...pointFlags(c,i).map(esc),i*c.t<c.cut?'月界前':'月界后']));
}
$('pointTable').ontoggle=()=>{if($('pointTable').open&&current)renderPoints(current)};
$('points').onclick=e=>{if(e.target.dataset.slot!==undefined){mark(+e.target.dataset.slot);$('plot').scrollIntoView({block:'center'})}};
function drawChart() {
  const c=current;
  if(!c)return;
  const svg=$('chart'),w=Math.max(235,svg.clientWidth),h=svg.clientHeight;
  const pad={l:w<390?39:47,r:14,t:29,b:26};
  const x=t=>pad.l+t/1440*(w-pad.l-pad.r);
  const th=c.site.th, levels=values(c.x);
  const low=Math.min(...levels,th), high=Math.max(...levels,th);
  const step=[5,10,20,25,50,100,200,250,500,1000,1500,2000,5000,10000].find(v=>v>=(high-low)/5)||10000;
  const a=Math.floor((low-step*.15)/step)*step, b=Math.ceil((high+step*.15)/step)*step;
  const y=v=>pad.t+(b-v)/(b-a)*(h-pad.b-pad.t);
  dimensions={x,y,w,h,pad};
  const cut=x(c.cut),left=pad.l,right=w-pad.r,bottom=h-pad.b;
  const line=(x1,y1,x2,y2,style)=>`<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" ${style}/>`;
  const text=(xx,yy,msg,anchor='middle',cls='')=>`<text x="${xx}" y="${yy}" class="${cls}" text-anchor="${anchor}">${msg}</text>`;
  const zone=c.m==='early'?[left,cut]:['late','late_low_only'].includes(c.m)?[cut,right]:null;
  const parts=[];
  if(zone)parts.push(`<rect x="${zone[0]}" y="${pad.t}" width="${zone[1]-zone[0]}" height="${bottom-pad.t}" fill="#e8f4f2"/>`);
  if(!c.full)parts.push(`<rect x="${left}" y="${pad.t}" width="${cut-left}" height="${bottom-pad.t}" fill="#f1f3f4"/>`,
    text((left+cut)/2,(bottom+pad.t)/2+35,`缺测 ${c.x.length-c.n} 点`));
  for(let v=a;v<=b;v+=step)parts.push(line(left,y(v),right,y(v),'stroke="#dce6e9"'),text(left-6,y(v)+4,fmt(v),'end'));
  for(let t=0;t<=1440;t+=w>535?180:360)parts.push(text(x(t),h-5,clock(t),t===1440?'end':t?'middle':'start'));
  const short=w<430;
  parts.push(line(cut,pad.t-4,cut,bottom,'stroke="#506d80" stroke-dasharray="3 3"'),
    text(Math.min(Math.max(cut,left+47),right-48),16,`${short?'月界':'UTC 月界'} ${clock(c.cut)}`,'middle','bound'));
  if(zone&&!short){
    const preceding=c.m==='early';
    const desc=c.m==='late_low_only'?'最低值吻合段':'摘要吻合段';
    const pos=preceding?left+2:right-2;
    if(zone[1]-zone[0]>142)parts.push(text(pos,16,desc,preceding?'start':'end'));
  }
  parts.push(line(left,y(th),right,y(th),'stroke="#ad531f" stroke-width="1.6" stroke-dasharray="6 4"'));
  let path='',previous=false;
  c.x.forEach((v,i)=>{
    if(v!==null)path+=(previous?'L':'M')+x(i*c.t).toFixed(2)+','+y(v).toFixed(2)+' ';
    previous=v!==null;
  });
  parts.push(`<path d="${path}" stroke="#006c6a" stroke-width="2.35" stroke-linecap="round" stroke-linejoin="round" fill="none"/>`);
  if(c.t===60)c.x.forEach((v,i)=>parts.push(`<circle cx="${x(i*c.t)}" cy="${y(v)}" r="2.6" fill="#006c6a"/>`));
  for(const stamp of [c.h,c.l])parts.push(`<rect x="${x(stamp[1])-4.5}" y="${y(stamp[0])-4.5}" width="9" height="9" stroke="#293b60" stroke-width="2" fill="white"/>`);
  const tx=c.cut<720?left+2:right-2;
  const ty=y(th)<pad.t+17?y(th)+15:y(th)-6;
  parts.push(`<g stroke="white" stroke-width="3.5" paint-order="stroke">${text(tx,ty,fmt(th),c.cut<720?'start':'end','orange')}</g>`);
  parts.push('<g id="marker"></g>');
  svg.setAttribute('viewBox',`0 0 ${w} ${h}`);
  svg.innerHTML=parts.join('');
  mark(marker);
}
function mark(i) {
  const c=current,{x,y,h,pad}=dimensions;
  marker=Math.max(0,Math.min(Math.round(i),c.x.length-1));
  const v=c.x[marker],t=marker*c.t,xx=x(t);
  $('marker').innerHTML=`<line x1="${xx}" y1="${pad.t}" x2="${xx}" y2="${h-pad.b}" stroke="#153549" stroke-opacity=".60"/>`+
    (v===null?'':`<circle cx="${xx}" cy="${y(v)}" r="5.2" stroke="white" stroke-width="2" fill="#006c6a"/>`);
  const names=c.t===6?['I','F','R','L','Q']:['I','L'];
  const flags=pointFlags(c,marker).map((s,j)=>`${names[j]}=${s}`).join(' ');
  const tag=v===null?'缺测':`${fmt(v)} mm`;
  $('pointData').innerHTML=`<b>${clock(t)} · ${tag}</b><span>Sigma ${fmt(c.s[marker])} mm</span><span class="flagtext">${esc(flags)}</span>`;
  $('cursor').value=marker;
  $('cursor').setAttribute('aria-valuetext',`${clock(t)} ${tag} ${flags}`);
}
function locate(e) {
  if(!current||!dimensions)return;
  const area=$('chart').getBoundingClientRect(),{pad,w}=dimensions;
  mark(((e.clientX-area.left)*w/area.width-pad.l)/(w-pad.l-pad.r)*current.x.length);
}
$('chart').onpointermove=e=>{if(e.pointerType==='mouse')locate(e)};
$('chart').onclick=locate;
$('cursor').oninput=e=>mark(+e.target.value);
$('peak').onclick=()=>mark(current.x.indexOf(Math.max(...values(current.x))));
$('trough').onclick=()=>mark(current.x.indexOf(Math.min(...values(current.x))));
new ResizeObserver(()=>drawChart()).observe($('plot'));
function shift(c,n,iso=false) {
  const day=new Date(c.d+'T00:00:00Z');
  day.setUTCDate(day.getUTCDate()+n);
  const s=day.toISOString().slice(0,10);
  return iso?s:s.replaceAll('-','');
}
function urls(c) {
  return ['daily_max_min',c.t===6?'water_level':'hourly_height'].map((product,j)=>
    `https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?product=${product}&application=climateretrofit`+
    `&begin_date=${shift(c,j-1)}&end_date=${shift(c,1-j)}&datum=STND&station=${c.id}&time_zone=lst&units=metric`+
    (j===0&&c.t===6?'&interval=6':'')+`&format=${j?'csv':'json'}`);
}
function saveCsv(name,rows) {
  const csvField=v=>v==null?'':'"'+String(v).replaceAll('"','""')+'"';
  const text=rows.map(row=>row.map(csvField).join(',')).join('\r\n')+'\r\n';
  const a=document.createElement('a');
  const url=URL.createObjectURL(new Blob(['\ufeff',text],{type:'text/csv;charset=utf-8'}));
  a.href=url;a.download=name;document.body.appendChild(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),2000);
}
function saveSummaries(name,rows) {
  saveCsv(name,[db.fields,...rows.map(c=>[c.id,c.site.name,c.site.state,c.site.offset,c.d,c.t,c.m,+!c.flags,
    c.h[2],c.l[2],c.h[0],c.max,c.l[0],c.min,c.dh,c.dl,c.site.th,+(c.max>=c.site.th),+(c.h[0]>=c.site.th),
    +c.changed,...urls(c)])]);
}
const fileKey=c=>`${c.id}_${c.d}_${c.t}min`;
$('exportFiltered').onclick=()=>saveSummaries('derived_extrema_filtered.csv',filtered);
$('exportCurrent').onclick=()=>saveSummaries(fileKey(current)+'_extrema.csv',[current]);
$('exportPoints').onclick=()=>{
  const c=current;
  saveCsv(fileKey(c)+'_points.csv',[
    ['station','lst_date','time_lst','offset_hours','spacing_min','datum','water_level_mm','sigma_mm','I',
     ...(c.t===6?['F','R','L','Quality']:['L']),'utc_month_piece','reported_max_time','reported_min_time',
     'grid_max_time','grid_min_time','nos_minor_mm','source_file','response_sha256'],
    ...c.x.map((v,i)=>[c.id,c.d,clock(i*c.t),c.site.offset,c.t,'STND',v,c.s[i],...pointFlags(c,i),
      i*c.t<c.cut?'early':'late',+(i*c.t===c.h[1]),+(i*c.t===c.l[1]),c.full?+(v===c.max):null,
      c.full?+(v===c.min):null,c.site.th,c.b,db.sources[c.b].sha256])
  ]);
};
const requested=keys.get(location.hash.slice(1));
applyFilters(requested||first);
if(controls.includes(requested))select(requested);

