(function(){
"use strict";
const id=name=>document.getElementById(name);
const text=(name,s)=>{id(name).textContent=s;};
const num=n=>n.toLocaleString("en-US");
const unpack=b64=>Uint8Array.from(atob(b64),c=>c.charCodeAt(0));
const cases=Reed8Cases;
const archive="https://github.com/sigrokproject/sigrok-dumps/tree/0ad13477abc959d37fc9a5acbd23901c371c9c76/";
const choices={
 rtc:{
   q:"文件名写着 32 kHz，方波打开了吗？",tag:"I²C / DS1307",seq:"八个寄存器 · 从 00 到 07",
   source:"总线由 Saleae Logic 兼容设备录制。原档名含 sqw32khz，录制只提供了时钟与数据线。",
   path:"i2c/rtc_dallas_ds1307",
   spec:"https://www.analog.com/media/en/technical-documentation/data-sheets/DS1307.pdf#page=9",
   note:"完整 2 毫秒录制，500 kHz。回放时每个采样点保持 24 个时钟。",
   edit:"把 SQWE 置 1",undo:"把 SQWE 恢复为 0",highlight:"SQWE",live:"时钟读数与方波设置"
 },
 lcd:{
   q:"两次锁存能写出哪个字母？",tag:"4-BIT / HD44780",seq:"前九个字符的写入字节",
   source:"ASIX Sigma2 以 50 MHz 录制，每 512 点取一点。保留的 30,907 点与原录制有相同的 68 个锁存值。",
   path:"display/hd44780",spec:"https://cdn.sparkfun.com/assets/9/5/f/7/b/HD44780.pdf#page=22",
   note:"仿真每点 7 拍，用于复核数据顺序，未按原始物理时间播放。",
   highlight:"首字母",live:"按写入先后拼接的文字"
 },
 spi:{
   q:"传感器第三次传回了什么？",tag:"SPI / ADXL345",seq:"第三次读出的六个原始字节",
   source:"ADALM2000 实录中从第 92,000 点开始的连续片段。文件头与说明中的采样率不同，只比较样点。",
   path:"spi/adxl345",spec:"https://www.analog.com/media/en/technical-documentation/data-sheets/adxl345.pdf#page=27",
   note:"仿真每点 17 拍。源资料中的采样率有冲突，不作真实时间推断。",
   edit:"翻转 Y 的最低位",undo:"还原 Y 的最低位",highlight:"Y · bit 0",live:"寄存器原始字 · X / Y / Z"
 }
};
let kind="rtc",edited=false,prepared,last=null,busy=false;
let pendingLab=null,injected=null;
const original={};
for(const k of Object.keys(choices))original[k]=unpack(resources.samples[k]);
function download(name,data,type){
    const a=document.createElement("a"),url=URL.createObjectURL(new Blob([data],{type}));
    a.download=name;a.href=url;document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),10000);
}
function jsonFile(name,data){download(name,JSON.stringify(data,null,2)+"\n","application/json");}
function syncLab(){
    const lab=id("lab").contentWindow?.Reed8Lab;
    if(!lab)return;
    const target=pendingLab || (last && !last.report.independentMismatch && last!==injected ? last : null);
    if(!target)return;
    const original=target==="original";
    const applied=original ? lab.openOriginal() :
        lab.openReplay(target.data,target.report,cases.decode);
    if(applied){
        pendingLab=null;
        injected=original ? last : target;
        id("lab").contentWindow.scrollTo(0,0);
    }
}
function show(which){
    if(!["home","lab","map","proof"].includes(which))which="home";
    for(const name of ["home","lab","map","proof"])id(name).hidden=name!==which;
    document.querySelectorAll("nav [data-view]").forEach(b=>{
        if(b.dataset.view===which)b.setAttribute("aria-current","page");
        else b.removeAttribute("aria-current");
    });
    if(which==="map" || which==="lab"){
        const frame=id(which);
        if(!frame.hasAttribute("srcdoc")){
            frame.addEventListener("load",()=>{
                for(const a of frame.contentDocument.querySelectorAll("a[href]")){
                    const go={"index.html":"lab","placement.html":"map"}[a.getAttribute("href")];
                    if(go)a.onclick=event=>{event.preventDefault();visit(go);};
                }
                if(which==="lab")syncLab();
            });
            frame.srcdoc=new TextDecoder().decode(unpack(resources.pages[which]));
        }
        else if(which==="lab")syncLab();
    }
    window.scrollTo(0,0);
    if(which==="home" && prepared)draw();
    if(which==="lab" && id("lab").contentWindow)id("lab").contentWindow.dispatchEvent(new Event("resize"));
}
function visit(which){if(location.hash==="#"+which)show(which);else location.hash=which;}
window.addEventListener("hashchange",()=>show(location.hash.slice(1)));
document.querySelectorAll("[data-view]").forEach(b=>b.onclick=()=>visit(b.dataset.view));
function updateQuickRun(){
    const button=id("mobile-play");
    button.hidden=!prepared || !id("result").hidden || id("home").hidden ||
        id("play").getBoundingClientRect().top<=innerHeight-36;
    button.disabled=busy;
    if(!button.hidden)button.textContent=busy?id("run-state").textContent:
        (prepared.sample.length>20000?"运行完整片段 · 约需一分钟":"运行并回读 "+num(prepared.sample.length)+" 点 →");
}
function draw(){
    if(!prepared||id("home").hidden)return;
    const {view:v,sample,indices}=prepared;
    const svg=id("scope-svg"),w=svg.clientWidth,h=svg.clientHeight;
    if(w<80)return;
    const a=Math.max(0,v.low),b=Math.min(sample.length-1,v.high);
    const x=i=>56+(i-a)*(w-73)/(b-a+1);
    const mode=v.pins.length,top=42,step=(h-top-12)/mode,wide=w>470;
    const nodes=[];
    function shape(kind,attrs,label){
        const n=document.createElementNS("http://www.w3.org/2000/svg",kind);
        for(const [key,val] of Object.entries(attrs))n.setAttribute(key,val);
        if(label!==undefined)n.textContent=label;
        nodes.push(n);
    }
    function mark(x,y,s,color,where="middle"){
        shape("text",{x,y,fill:color,"font-size":wide?13:11,"font-family":"Consolas,monospace","text-anchor":where},s);
    }
    svg.setAttribute("viewBox","0 0 "+w+" "+h);
    svg.setAttribute("aria-label",v.label+"，回放样点 "+a+" 至 "+b+"，二进制 "+v.valueBits);
    for(let j=0;j<=20;j++){
        const pos=56+j*(w-73)/20;
        shape("path",{d:"M"+pos+" 34V"+(h-8),stroke:"#15292f","stroke-width":1});
    }
    for(const [i,s,flag] of v.markers){
        const pos=x(i);
        if(flag)shape("rect",{x:pos-10,y:9,width:20,height:h-18,rx:4,fill:"#ffc866","fill-opacity":0.09});
        shape("path",{d:"M"+pos+" 32V"+(h-11),stroke:flag?"#ffc866":"#42575c","stroke-dasharray":"3 4",opacity:flag ? 0.95 : 0.8});
        mark(pos,24,s,flag?"#ffc866":"#c9d7d8");
    }
    v.pins.forEach(([name,bit],j)=>{
        const center=top+step*(j+.5),amp=Math.min(25,step*.28);
        const y=i=>center+(((sample[i]>>>bit)&1)?-amp:amp);
        const color=["#75ebc6","#86baff","#edafc6","#e5ca85","#92c8d8","#b19adf"][j];
        mark(42,center+4,name,color,"end");
        shape("line",{x1:56,x2:w-16,y1:center,y2:center,stroke:"#25343b"});
        let d="M"+x(a)+" "+y(a);
        for(let i=a+1;i<=b;i++)if(y(i)!==y(i-1))d+="H"+x(i)+"V"+y(i);
        d+="H"+x(b+1);
        shape("path",{d,fill:"none",stroke:color,"stroke-linejoin":"round","stroke-width":wide?2.2:1.7});
        if(name==="SDA"||name==="MISO"||name==="E"){
            for(const [i,,flag] of v.markers)if(flag)shape("circle",{cx:x(i),cy:y(i),r:4,fill:"#ffc866",stroke:"#081116","stroke-width":1.7});
        }
    });
    svg.replaceChildren(...nodes);
    text("range","波形区间 #"+a+" – #"+b);
    text("plot-highlight",choices[kind].highlight+"  ·  #"+v.target);
    updateQuickRun();
}
function selectCase(which){
    if(busy)return;
    kind=which;edited=false;id("letter").value="H";id("full").checked=false;
    document.querySelectorAll("[data-case]").forEach(b=>b.setAttribute("aria-pressed",String(b.dataset.case===kind)));
    refresh();
}
function refresh(){
    last=null;id("result").hidden=true;
    id("run-state").classList.remove("error");id("progress").firstElementChild.style.width="0%";
    const meta=choices[kind];
    const edit=edited?(kind==="lcd"?id("letter").value:true):false;
    prepared=cases.prepare(kind,original[kind],edit,id("full").checked);
    const {view:v,sample,diff}=prepared,fast=sample.length<original[kind].length;
    text("signal-title",meta.q);text("plot-tag",meta.tag);
    text("source-label",edited?"已修改输入":fast?"实录 · 已缩短":"来自实录");
    id("source-label").classList.toggle("changed",edited);
    text("detail",v.detail);
    text("byte-label",v.label);text("byte","0x"+cases.hex(v.byte));
    id("bits").replaceChildren(...Array.from(v.valueBits,(val,i)=>{
        const d=document.createElement("span");d.textContent=val;
        d.title="bit "+(7-i);if(v.bit===7-i || kind==="lcd" && (edited && "01001000"[i]!==val))d.className="on";return d;
    }));
    text("seq-label",meta.seq);text("input-seq",v.seq);text("explain",v.explain);
    text("preview-label","输入预览 · "+meta.live);text("input-result",v.result);
    text("rate-note",(fast?"快速模式从每段相同电平中保留首尾，共 "+num(sample.length)+" 点。":"")+meta.note);
    text("run-state","待运行 · "+num(sample.length)+" 点 · 分频 "+prepared.divisor);
    text("play",sample.length>20000?"运行完整片段 · 约需一分钟":"运行电路并回读  →");
    id("edit").hidden=kind==="lcd";id("character").hidden=kind!=="lcd";
    id("restore").hidden=kind!=="lcd" || !edited;
    if(kind!=="lcd")text("edit",edited?meta.undo:meta.edit);
    id("edit").setAttribute("aria-pressed",String(edited));
    text("changed",diff?"源片段 "+num(original[kind].length)+" 点中改写 "+num(diff)+" 点"+
         (fast?"，快速回放 "+num(sample.length)+" 点":""):"");
    id("mode-line").hidden=kind==="rtc";
    text("full-title","使用完整片段 · "+num(original[kind].length)+" 点");
    text("source",meta.source);
    id("record-link").href=archive+meta.path;id("device-link").href=meta.spec;
    draw();
}
async function run(){
    if(busy)return;
    busy=true;last=null;id("result").hidden=true;
    const buttons=document.querySelectorAll(".cases button,.editrow button,.editrow select,#controls input,#play");
    buttons.forEach(b=>b.disabled=true);
    id("run-state").classList.remove("error");
    const {sample,divisor,indices,view}=prepared;
    const source=sample.slice();
    const oldText=id("play").textContent;text("play","正在运行电路…");
    try{
        if(typeof WebAssembly!=="object")throw Error("浏览器未启用 WebAssembly，请换用支持该功能的浏览器。");
        const r=await Reed8RTL.replay(sample.slice(),divisor,({stage,progress})=>{
            text("run-state",stage+" · "+Math.floor(progress*100)+"%");
            updateQuickRun();
            id("progress").firstElementChild.style.width=progress*100+"%";
        });
        let diff=Math.abs(r.data.length-source.length);
        for(let i=0;i<Math.min(r.data.length,source.length);i++)if(r.data[i]!==source[i])diff++;
        const failed=diff!==0 || diff!==r.mismatch;
        const out=failed?null:cases.decode(kind,r.data);
        if(out && out.result!==view.result)throw Error("解码结果与输入不一致");
        const title=failed?"回传数据与输入不一致":"逐字节相同 · 共 "+num(source.length)+" 点";
        text("run-state",title);
        text("live-tag",failed?"回传不一致":"串口回读 · "+choices[kind].live);
        text("live-result",failed?num(diff)+" 处差异":out.result);
        text("live-meta",num(r.cycles)+" 个时钟 · 触发点 #"+r.trigger+
             "\n发送 "+num(r.txBytes)+" B · 收到 "+num(r.rxBytes)+" B · "+num(diff)+" 处差异");
        id("result").classList.toggle("failed",failed);
        const {data,...counters}=r;
        const report={
            kind,scope:"Reed 8 CXXRTL digital simulation, no board",source:id("record-link").href,
            model_sha256:resources.report.model.model_sha256,
            modified:edited,fullSegment:source.length===original[kind].length,
            originalLength:original[kind].length,divisor,independentMismatch:diff,
            input: Array.from(source),sourceIndices:indices,received:Array.from(data),
            decoded:out?out.result:null,uart:counters
        };
        last={data,report};
        id("open-replay").disabled=failed;
        id("result").hidden=false;
        if(!id("home").hidden && id("result").getBoundingClientRect().bottom>innerHeight)
            id("result").scrollIntoView({behavior:matchMedia("(prefers-reduced-motion: reduce)").matches?"instant":"smooth",block:"nearest"});
    }catch(e){
        text("run-state","运行失败 · "+e.message);id("run-state").classList.add("error");
    }finally{
        busy=false;buttons.forEach(b=>b.disabled=false);text("play",oldText);updateQuickRun();
    }
}
for(const c of "ABCDEFGHIJKLMNOPQRSTUVWXYZ")id("letter").add(new Option(c,c));
id("letter").onchange=()=>{edited=id("letter").value!=="H";refresh();};
id("restore").onclick=()=>{edited=false;id("letter").value="H";refresh();};
id("edit").onclick=()=>{edited=!edited;refresh();};
id("full").onchange=refresh;id("play").onclick=run;
id("mobile-play").onclick=run;
window.addEventListener("scroll",updateQuickRun,{passive:true});
id("save-raw").onclick=()=>{if(last)download("reed8-"+kind+".bin",last.data,"application/octet-stream");};
id("save-report").onclick=()=>{if(last)jsonFile("reed8-"+kind+".json",last.report);};
id("open-replay").onclick=()=>{if(last){pendingLab=last;visit("lab");}};
id("open-rtc").onclick=()=>{pendingLab="original";visit("lab");};
id("proof-download").onclick=()=>jsonFile("reed8-verification.json",resources.report);
text("proof-meta",JSON.stringify(resources.report,null,2));
document.querySelectorAll("[data-case]").forEach(b=>b.onclick=()=>selectCase(b.dataset.case));
window.addEventListener("resize",draw);
selectCase("rtc");
show(location.hash.slice(1));
})();
