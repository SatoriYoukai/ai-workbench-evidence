"use strict";
function readStats(mode,r) {
  return r ? [r[0], r[mode==="move"?2:1], mode==="pair"?r[2]:null] : [0,0,null];
}
function summaries(mode,rows,limit) {
  let total=0,missing=0,days=0,alerts=0,ratioFlags=0,peak=-1,max=-1;
  for(const [k,r] of Object.entries(rows)){
    const [n,m,l]=readStats(mode,r);
    total+=n;missing+=m;days++;
    if (m>max){peak=+k;max=m;}
    if (l!==null && l>=limit) alerts++;
    if (n>=limit && m*100>=n*95) ratioFlags++;
  }
  return {total,missing,days,alerts,ratioFlags,peak};
}
function globalAlerts(data,limit) {
  const events=[];
  for(const [key,rows] of Object.entries(data.pairs)){
    const ids=[],unique=[];
    for(const [k,r] of Object.entries(rows)){
      if(r[2]>=limit){
        ids.push(+k);
        if(100*r[1]<95*r[0])unique.push(+k);
      }
    }
    if(ids.length)events.push({key,ids,unique});
  }
  return events.sort((a,b)=>b.ids.length-a.ids.length || a.key.localeCompare(b.key));
}
if(typeof module!=="undefined") module.exports={readStats,summaries,globalAlerts};
else {
const el=s=>document.getElementById(s);
const d=JSON.parse(el("records").textContent);el("records").remove();
const state={key:"Red|0|70075|70077",index:d.dates.indexOf("2026-08-13"),mode:"pair",limit:20};
const fmt=n=>n.toLocaleString("en-US");
const pct=(m,n)=>n?(100*m/n).toFixed(2)+"%":"—";
const table=()=>state.mode==="pair"?d.pairs:d.raw;
const label=k=>{
  const [line,dr,a,b]=k.split("|");
  return line+" · "+d.names[a]+" "+a+(b?" → "+d.names[b]+" "+b:"")+" · 方向 "+dr;
};
const presets={red:["pair","Red|0|70075|70077","2026-08-13"],
  blue:["pair","Blue|0|70049|70047","2026-09-18"],
  raw:["stop","Blue|1|70050","2026-09-17"],
  empty:["pair","Red|0|70075|70077","2026-09-09"],
  missing:["pair","Red|0|70075|70077","2026-01-06"]};
function option(node,key,title) { node.add(new Option(title,key)); }
function set(mode,key,date) {
  state.mode=el("mode").value=mode;
  state.key=key;state.index=d.dates.indexOf(date);
  el("line").value=key.split("|")[0];el("filter").value="";
  rebuild();
}
function rebuild(){
  const filter=el("filter").value.trim().toLowerCase().split(/\s+/);
  const line=el("line").value;
  const keys=Object.keys(table()).filter(k=>(!line||k.startsWith(line+"|"))&&filter.every(v=>label(k).toLowerCase().includes(v)));
  keys.sort((a,b)=>label(a).localeCompare(label(b)));
  const node=el("target"); node.replaceChildren();
  keys.forEach(k=>option(node,k,line?label(k).split(" · ").slice(1).join(" · "):label(k)));
  el("found").textContent="方向与站台（"+keys.length+"）";
  node.disabled=!keys.length; el("dashboard").hidden=!keys.length;el("noMatch").hidden=!!keys.length;
  if(!keys.length)return;
  if(!keys.includes(state.key))state.key=keys[0];
  node.value=state.key;
  draw();
}
function color(i,n,m){
  if(d.state[i]===-1)return "#162f38";
  if(d.state[i]===0)return "#7e878e";
  if(!n)return "#e2e4e3";
  const x=m/n;let left=[220,235,227],right=[231,179,91],u=x*2;
  if(x>0.5){left=right;right=[172,55,47];u-=1;}
  return "rgb("+left.map((v,i)=>Math.round(v+(right[i]-v)*u)).join(",")+")";
}
function short(i) {
  const [n,m,l]=readStats(state.mode,table()[state.key][i]);
  return d.dates[i]+"　"+(d.state[i]===-1?"索引未列":d.state[i]===0?"整份日表为空":!n?"无符合条件的记录":
    "缺失 "+m+" / "+n+"（"+pct(m,n)+"）"+(l===null?"":"，最长连续 "+l+" 对"));
}
function textNode(tag,title,className="") {
  const node=document.createElement(tag);node.textContent=title;node.className=className;return node;
}
function draw(){
  const parent=el("calendar");parent.replaceChildren();
  el("title").textContent=label(state.key);
  const rows=table()[state.key],p=state.mode==="pair";
  const stats=summaries(state.mode,rows,state.limit);
  const items=[[fmt(stats.total),p?"合格记录对":"原始行"],[fmt(stats.missing),"缺失"],[pct(stats.missing,stats.total),"缺失率"],[stats.days,"有样本的天数"]];
  if(p)items.push([stats.alerts,"连缺达标天数"],[stats.ratioFlags,"日占比达标天数"]);
  el("totals").replaceChildren(...items.map(([n,desc])=>{const span=textNode("span",desc);span.prepend(textNode("strong",n));return span;}));
  el("legendHelp").textContent=p?"白点表示连续缺失至少 "+state.limit+" 对。点击色块查看当天。":"站台原始行按方向统计，含未能组成相邻记录对的行。";
  el("peak").onclick=()=>focusDay(stats.peak);
  parent.append(textNode("span",""));
  for(let day=1;day<=31;day++)parent.append(textNode("span",day,"dayhead"+(day===1||day%5===0?" major":"")));
  for(let month=1;month<=12;month++){
    parent.append(textNode("span",month+"月","month"));
    for(let day=1;day<=31;day++){
      const date="2026-"+String(month).padStart(2,"0")+"-"+String(day).padStart(2,"0");
      const i=d.dates.indexOf(date);
      if(i===-1){parent.append(textNode("span",""));continue;}
      const [n,m,l]=readStats(state.mode,rows[i]);
      const cell=textNode("button","","cell"+(l!==null&&l>=state.limit?" flag":""));
      cell.style.backgroundColor=color(i,n,m);cell.title=short(i);cell.id="date"+i;
      cell.setAttribute("aria-label",cell.title);cell.tabIndex=-1;
      cell.onpointerenter=()=>el("hover").textContent=short(i);
      cell.onclick=()=>focusDay(i);
      cell.onkeydown=e=>{
        const step={ArrowLeft:-1,ArrowRight:1,ArrowDown:7,ArrowUp:-7}[e.key];
        if(step){e.preventDefault();focusDay(i+step);el("date"+state.index).focus();}
      };
      parent.append(cell);
    }
  }
  parent.onpointerleave=()=>el("hover").textContent=short(state.index);
  focusDay(state.index);
}
function focusDay(i){
  if(i<0||i>=d.dates.length)return;
  const previous=document.querySelector(".cell.active");
  if(previous){previous.classList.remove("active");previous.tabIndex=-1;previous.setAttribute("aria-pressed","false");}
  state.index=i;
  const cell=el("date"+i);cell.classList.add("active");cell.tabIndex=0;cell.setAttribute("aria-pressed","true");
  el("date").value=d.dates[i];el("prev").disabled=!i;el("next").disabled=i===d.dates.length-1;
  el("hover").textContent=short(i);
  for(const button of document.querySelectorAll("[data-preset]")){
    const [mode,key,date]=presets[button.dataset.preset];
    button.setAttribute("aria-pressed",String(mode===state.mode&&key===state.key&&date===d.dates[i]));
  }
  const [line,dr,a,b]=state.key.split("|"),p=state.mode==="pair";
  const row=table()[state.key][i];
  const [n,m,l]=readStats(state.mode,row);
  const second=line+"|"+dr+"|"+(b||a);const target=d.raw[second][i];
  const flag=l!==null&&l>=state.limit;
  el("signal").className=flag||n&&m*2>=n?"warn":"";
  el("jump").hidden=!p;el("jump").onclick=()=>set("stop",second,d.dates[i]);
  const download=el("src");
  download.hidden=d.state[i]===-1;
  download.href="https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/"+d.dates[i]+"-subway-on-time-performance-v1.parquet";
  const dl=el("values");dl.replaceChildren();
  function add(k,v){dl.append(textNode("dt",k),textNode("dd",v));}
  const status=el("signal"),desc=el("description");
  if(d.state[i]!==1){
    status.textContent=d.state[i]===0?"日表存在，但全表零行":"当天未列入索引";
    desc.textContent=d.state[i]===0?"整份日表没有任何线路的记录。它不代表所有列车都停运。":"取得的官方索引中不含该服务日，没有纳入统计。";
    return;
  }
  if(!n){
    status.textContent=p?"没有合格记录对":"没有该站台的原始行";
    desc.textContent=p?"当天存在全网记录，但无法按当前筛选规则配成这一段。可切换至下站原始行，检查到站时刻是否缺少。":"日表内没有该线路、方向和站台号对应的行。不能推断车辆是否经过。";
  }else if(p){
    status.textContent=flag?"连续缺失 "+l+" 对":"缺失 "+m+" / "+n+" 对";
    const ratio=n>=state.limit&&100*m>=95*n;
    desc.textContent=flag?(ratio?"连续条数和整日占比均达到提醒门槛。":"整日缺失率低于 95%，但连续缺失达到门槛。"):n<state.limit?"当天样本少于所选门槛。":ratio?"整日占比达到门槛，但没有足够长的连续缺失。":"未达到所选连缺门槛。";
    const hit=d.flags.find(r=>r.service_date===d.dates[i]&&r.route_id===line&&r.prev_id===a&&r.stop_id===b);
    if(hit&&hit.first_trip&&flag&&state.limit===20){
      desc.textContent+=" 该段首条合格缺失到站 "+hit.first_b_stop_boston.slice(11,19)+"，车次 "+hit.first_trip+"。第 20 条为 "+hit.threshold_b_stop_boston.slice(11,19)+"。";
    }
    add("合格站间对",n);add("移动时刻缺失",m+" / "+n);
    add("当日缺失率",pct(m,n));add("当天最长连缺",l);
  }else{
    status.textContent=(state.mode==="stop"?"到站":"移动")+"时刻缺失 "+m+" / "+n;
    desc.textContent="这里直接统计站台原始行。始发站等处可能本来就没有前段移动记录，缺失不等于服务异常。";
    add("所选字段缺失率",pct(m,n));
  }
  if(target){
    add((p?"下站 ":"")+String(b||a)+" 原始行",target[0]);
    add("到站时刻缺失",target[1]);
    add("原始移动时刻缺失",target[2]);add("站序为 1 的行数",target[3]);
  }else if(p)add("下站原始行","0");
}
function showAlerts(){
  const events=globalAlerts(d,state.limit);
  const target=el("alerts");target.replaceChildren();
  const count=events.reduce((x,r)=>x+r.ids.length,0);
  const days=new Set(events.flatMap(e=>e.ids)).size;
  el("alertHeadline").textContent="全网连续缺失至少 "+state.limit+" 对　·　"+count+" 个区间日，涉及 "+days+" 天";
  for(const e of events){
    const day=e.unique[0]??e.ids[0];
    const button=textNode("button",label(e.key)+"　"+e.ids.length+" 天　·　首次 "+d.dates[e.ids[0]]+"　·　仅连缺规则多检出 "+e.unique.length+" 天");
    button.onclick=()=>{set("pair",e.key,d.dates[day]);el("dashboard").scrollIntoView({block:"start"});};
    target.append(button);
  }
}
function exportRows(){
  const [line,dr,a,b=""]=state.key.split("|");
  const rows=table()[state.key];
  const result=["service_date,route_id,direction_id,first_id,second_id,mode,status,n,missing,longest"];
  for(let i=0;i<d.dates.length;i++){
    const r=rows[i], [n,m,l]=readStats(state.mode,r);
    const status=d.state[i]===-1?"unlisted":d.state[i]===0?"empty_file":n?"eligible":"no_sample";
    result.push([d.dates[i],line,dr,a,b,state.mode,status,n||"",n?m:"",n&&l!==null?l:""].join(","));
  }
  const url=URL.createObjectURL(new Blob([result.join("\r\n")+"\r\n"],{type:"text/csv;charset=utf-8"}));
  const aLink=document.createElement("a");aLink.href=url;aLink.download=["MBTA",state.mode,line,dr,a,b].filter(Boolean).join("-")+".csv";
  document.body.append(aLink);aLink.click();aLink.remove();
  setTimeout(()=>URL.revokeObjectURL(url),500);
}
for(const line of Array.from(new Set(Object.keys(d.raw).map(k=>k.split("|")[0]))).sort())option(el("line"),line,line);
for(const b of document.querySelectorAll("[data-preset]"))b.onclick=()=>set(...presets[b.dataset.preset]);
el("mode").onchange=()=>{
  const [line,dir,a,b]=state.key.split("|");
  state.mode=el("mode").value;
  if(state.mode!=="pair"&&b)state.key=[line,dir,b].join("|");
  else if(state.mode==="pair"&&!b){
    state.key=Object.keys(d.pairs).find(k=>k.startsWith(line+"|"+dir+"|")&&k.endsWith("|"+a))||"";
  }
  rebuild();
};
el("line").onchange=rebuild;el("filter").oninput=rebuild;
el("target").onchange=()=>{state.key=el("target").value;draw();};
el("date").onchange=()=>{const i=d.dates.indexOf(el("date").value);focusDay(i<0?state.index:i);};
el("prev").onclick=()=>focusDay(state.index-1);
el("next").onclick=()=>focusDay(state.index+1);
el("limit").onchange=()=>{state.limit=Number(el("limit").value);showAlerts();rebuild();};
el("export").onclick=exportRows;
showAlerts();set(...presets.red);
}

