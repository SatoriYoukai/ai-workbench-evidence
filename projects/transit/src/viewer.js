"use strict";
const el = id => document.getElementById(id);
const DATA = JSON.parse(el("payload").textContent);
el("payload").remove();
const dayKeys = Object.keys(DATA.days);
const isoDate = d => d.slice(0,4)+"-"+d.slice(4,6)+"-"+d.slice(6);
const time = seconds => [Math.floor(seconds/3600)%24,Math.floor(seconds/60)%60,seconds%60].map(v=>String(v).padStart(2,"0")).join(":");
const duration = s => (Math.floor(s / 60) ? Math.floor(s / 60)+" 分 " : "")+(s % 60 ? s%60+" 秒" : s>=60?"":"0 秒");
const count = n => n.toLocaleString("en-US");
const pct = (a,b) => (a*100/b).toFixed(2)+"%";
const esc = text => String(text).replace(/[&<>"']/g,m=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[m]));
const defaultTip = "8 月 13 日，南行 211 段中有 123 段缺失。从 13:03 到站的车次起，缺口一直延续到样本末尾。7 月 16 日和 9 月 9 日的日文件为空。";
const dateKey = () => el("date").value.replaceAll("-","");
let mode="interval", picked="park", active=[];
function chart(){
  for(const [id,key,title] of [["south","s","南行"],["north","n","北行"]]){
    const node=el(id);
    let missing=0,total=0;
    for(const date of dayKeys){
      const [n,m]=DATA.days[date][key]||[0,0];
      missing+=m; total+=n;
      const mark=document.createElement("i");
      const f=n?m/n:0;
      const rgb=[199-25*f,222-168*f,215-170*f].map(Math.round);
      mark.style.background=n?"rgb("+rgb.join(",")+")":"#dddcd5";
      const text=isoDate(date)+"　"+title+"　"+(n?m+" / "+n+" 段缺失（"+pct(m,n)+"）":"没有可用于计算的站间记录");
      mark.title=text;
      mark.addEventListener("pointerenter",()=>el("charttip").textContent=text);
      mark.addEventListener("click",()=>{el("date").value=isoDate(date);picked="";relist();el("lookup").scrollIntoView()});
      node.append(mark);
    }
    node.addEventListener("pointerleave",()=>el("charttip").textContent=defaultTip);
    el(key+"rate").textContent=pct(missing,total);
  }
  el("charttip").textContent=defaultTip;
}
function chooseExample(kind){
  const record=DATA.examples[kind];
  if(!record)return;
  const [date,clock,line,trip]=record;
  picked=kind;
  el("date").value=isoDate(date);
  el("clock").value=time(clock).slice(0,5);
  el("line").value="";
  mode="interval";el("twP").value=133;el("twD").value=322;
  relist(trip,line);
}
function relist(trip,line){
  const key=dateKey(), day=DATA.days[key];
  active=day?day.g.filter(z=>!el("line").value||z[1]===el("line").value):[];
  const [hh,mm]=(el("clock").value||"07:00").split(":").map(Number);
  const goal=hh*3600+mm*60;
  const train=el("train");
  train.replaceChildren();
  let nearest=0;
  active.forEach(([t,branch,id],j)=>{
    train.add(new Option(time(t)+" · "+branch+" · "+id,String(j)));
    if(Math.abs(t-goal)<Math.abs(active[nearest][0]-goal))nearest=j;
  });
  const special=active.findIndex(a=>a[2]===trip&&a[1]===line);
  train.selectedIndex=special>=0?special:nearest;
  draw();
}
function setStep(dir){
  const pos=el("train").selectedIndex+dir;
  if(pos<0||pos>=active.length)return;
  el("train").selectedIndex=pos;
  el("clock").value=time(active[pos][0]).slice(0,5);
  picked="";draw();
}
function status(a,b){
  if(a.low===1800&&b.low===1800)return "两条路线在 30 分钟内都查不到完整到达记录";
  if(a.high<b.low)return "本站换乘更早，至少相差 "+duration(b.low-a.high);
  if(b.high<a.low)return "走地下通道更早，至少相差 "+duration(a.low-b.high);
  if(a.low===a.high&&a.low===b.low&&a.low===b.high)return "两条路线都在同一时刻到达南站";
  if(a.high===b.low)return "本站换乘可能更早，也可能同时到达";
  if(b.high===a.low)return "走地下通道可能更早，也可能同时到达";
  return "两条路线都有可能先到，结果取决于赶上哪班车";
}
function routeCard(answer,id,ts){
  const first=id==="park";
  const {low,high,ready,trains,mayMiss}=answer;
  const destination=x=>x===1800?"≥ 30 分":time(ts+x);
  let head=low===high?destination(low):destination(low)+" – "+destination(high);
  if(!trains.length)head="没有可用记录";
  const at=first?"Park Street":"Downtown Crossing";
  let info="候选车次 "+trains.length+" 趟";
  if(mayMiss)info+="，也可能没有下一趟可查记录";
  if(!trains.length)info="缺少可用的下一班记录，无法推断是否停运";
  if(trains.length===1&&!mayMiss)info="候选车次 "+esc(trains[0].id);
  return '<h3><span class="tag">'+(first?"A":"B")+"</span>"+(first?"在本站换红线":"经地下通道走到下一站")+"</h3>"+
    '<p class="caption">到达 South Station 的可能时刻</p><div class="metric">'+head+'</div>'+
    '<p class="note">'+info+'</p><ul class="journey">'+
    '<li><span class="mono">'+time(ts)+'</span>绿线到达 Park Street</li>'+
    '<li><span class="mono">'+time(ready)+'</span>到达 '+at+' 红线站台</li>'+
    '<li>'+(low===1800?"30 分钟内无法确认到达":"全程 "+duration(low)+(low!==high?" 至 "+(high===1800?"至少 30 分":duration(high)):""))+'</li></ul>';
}


function draw(){
  const day=DATA.days[dateKey()], idx=el("train").selectedIndex;
  for(const b of document.querySelectorAll("[data-mode]")){
    b.classList.toggle("active",b.dataset.mode===mode);
    b.setAttribute("aria-pressed",String(b.dataset.mode===mode));
  }
  for(const b of document.querySelectorAll("[data-case]")){
    b.classList.toggle("active",b.dataset.case===picked);
    b.setAttribute("aria-pressed",String(b.dataset.case===picked));
  }
  const dp=el("twP").valueAsNumber,dd=el("twD").valueAsNumber;
  const valid=[dp,dd].every(n=>Number.isInteger(n)&&n>=0&&n<=1200);
  const ready=idx!==-1&&idx<active.length&&valid&&day;
  el("empty").hidden=!!ready;
  el("event").hidden=el("proof").hidden=!ready;
  el("prev").disabled=idx<1;
  el("next").disabled=idx<0||idx>=active.length-1;
  if(!ready){
    el("empty").textContent=!day?"请选择 2026 年 7 月 1 日到 12 月 30 日的日期。":
      !valid?"换乘用时须为 0 至 1,200 的整数秒。":
      ["20260716","20260909"].includes(dateKey())?"当天的官方日文件为空，请换一个日期。":
      !day.g.length?"当天没有符合条件的绿线到站记录。这不能证明线路停运。":"当天这条绿线支线没有符合条件的到站记录，请切换支线。";
    return;
  }
  const [t,line,trip]=active[idx];
  const a=firstBoardable(day.p,t,dp,mode),b=firstBoardable(day.d,t,dd,mode);
  el("start").innerHTML='<span class="linebadge">'+esc(line)+'</span> 绿线到站 <strong>'+time(t)+'</strong><span class="note">'+el("date").value+'　车次 '+esc(trip)+"</span>";
  let label=status(a,b);
  if(!a.trains.length||!b.trains.length)label="其中至少一条路径没有可用记录，无法比较";
  else if(a.low===1800||b.low===1800)label="至少一条路线达到 30 分钟计时上限";
  el("verdict").textContent=label;
  el("park").innerHTML=routeCard(a,"park",t);el("walk").innerHTML=routeCard(b,"walk",t);
  let reason="";
  if(mode==="recorded")reason="这里剔除了没有有效发车时间的红线列车。没有可用记录不能解读为当天没有列车经过。";
  else if(!a.trains.length||!b.trains.length)reason="两条路线的候选班次可能受当日档案、临时运营安排或服务时段影响，没有记录无法等同于无法出行。";
  else if((a.high!==a.low||b.high!==b.low))reason="至少一班车可在你到站前或到站后离开。结果保留了所有能最先登上的班次，不额外假设列车会等候。";
  else if(a.trains.some(z=>z.m===null))reason="即使缺少移动时间，这次仍能锁定到达结果。按时间先后排除其他班次后，所有可能情况都给出同一时刻。";
  else reason="本次判断使用前后两站之间可用的发车代理时间。该时间来自车辆移动状态，未记录实际关门时刻。";
  if(dp<43||dd<232)reason+=" 你设定的换乘时间低于官方最短步行估计，只适合做假设检验。";
  if(mode==="platform")reason+=" 本模式将未记录的发车时间限制在同站台下一趟可见列车到站前至少一秒，不改变已记录的移动时间。";
  if(mode==="interval"&&a.low<b.high&&b.low<a.high)reason+=" 本模式允许重叠的发车区间出现不同先后顺序，可以切换到假设前车先离站再比较。";
  if(trip.startsWith("NONREV-")||[...a.trains,...b.trains].some(z=>z.id.startsWith("NONREV-")))
    reason+=" 这里还有带 NONREV 前缀的车次，无法由这一记录确认载客资格。";
  if(day.g.some(z=>z[2]===trip&&z[1]!==line))
    reason+=" 同一车次编号还出现在另一条支线上，需核对原表。";
  el("reason").textContent=reason;
  const tbody=el("evidence");tbody.replaceChildren();
  for(const [letter,ans] of [["A · Park Street",a],["B · Downtown Crossing",b]]){
    for(const train of ans.trains){
      const row=document.createElement("tr");
      for(const value of [letter,train.id,time(train.a),train.m===null?"缺失或无效":time(train.m),time(train.b),train.lo===train.hi?time(train.lo):time(train.lo)+"–"+time(train.hi),time(train.c)]){
        const cell=document.createElement("td");cell.textContent=value;row.append(cell);
      }
      tbody.append(row);
    }
  }
  const url="https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/"+isoDate(dateKey())+"-subway-on-time-performance-v1.parquet";
  el("source").innerHTML='本站方案用 70075 → 70077 → 70079，步行方案用 70077 → 70079。下一站记录中的 move_timestamp 代表上一站发车的代理时刻。换算时用 America/New_York 时区。<br><a target="_blank" rel="noreferrer" href="'+url+'">下载当天 MBTA 原始数据（Parquet）</a>　文件可能由官方重新生成。';
}
for(const btn of document.querySelectorAll("[data-case]"))btn.addEventListener("click",()=>chooseExample(btn.dataset.case));
for(const btn of document.querySelectorAll("[data-mode]"))btn.addEventListener("click",()=>{mode=btn.dataset.mode;picked="";draw()});
for(const id of ["date","clock","line"])el(id).addEventListener("change",()=>{picked="";relist()});
el("train").addEventListener("change",()=>setStep(0));
el("prev").addEventListener("click",()=>setStep(-1));
el("next").addEventListener("click",()=>setStep(1));
for(const id of ["twP","twD"])el(id).addEventListener("input",()=>{picked="";draw()});
el("reset").addEventListener("click",()=>{mode="interval";el("twP").value=133;el("twD").value=322;picked="";draw()});
chart();
chooseExample("park");

