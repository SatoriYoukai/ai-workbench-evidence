// Protocol views for the three recorded examples. The probe clock is distinct
// from each bus clock. Indices count samples, starting at zero.
(function(g){
"use strict";
const hex=x=>x.toString(16).toUpperCase().padStart(2,"0");
const demand=(ok,reason)=>{ if(!ok)throw Error(reason); };
const bits=(x,width=8)=>x.toString(2).padStart(width,"0");
function signed(lo,hi) { return ((lo | (hi<<8))<<16)>>16; }
function clock(data){
    const decoded=g.Reed8I2C.decodeI2C(data,{rateHz:500000});
    const d=g.Reed8I2C.analyzeDS1307(decoded);
    demand(d && d.startReg===0 && d.readCount===8,"无法确认从寄存器 0 开始的八字节读操作");
    const bytes=d.readBytes.map(b=>b.value);
    const hour=bytes[2],control=bytes[7],last=d.readBytes[7];
    const decimal=x=>(x>>>4)*10+(x&15);
    const h=hour&64 ? decimal(hour&31)%12+(hour&32?12:0) : decimal(hour&63);
    const time=[h,decimal(bytes[1]&127),decimal(bytes[0]&127)]
        .map(x=>String(x).padStart(2,"0")).join(":");
    const rate=["1 Hz","4.096 kHz","8.192 kHz","32.768 kHz"][control&3];
    const enabled=!!(control&16);
    return {time,bytes,control,enabled,rate,last,
        result:time+" · "+(enabled?"允许输出":"关闭输出"),
        byte:control,label:"寄存器 07",seq:bytes.map(hex).join("  "),
        pins:[["SCL",0],["SDA",1]], low:last.startSample-4, high:last.ackEndSample+3,
        markers:last.bits.map(b=>[b.startSample,String(b.value),b.bitIndex===4])
                 .concat([[last.ackSample,last.ack?"A":"N",false]]),
        valueBits:bits(control),bit:4,target:last.bits[3].startSample,
        explain:"第 4 位 SQWE 为 "+Number(enabled)+"。低两位选中 "+rate+
            " 档。"+(enabled?"寄存器允许输出方波。":"此时方波输出关闭。")+
            "小时字节 0x"+hex(hour)+" 表示下午 8 点。",
        detail:"0x68 先作总线地址，后来又作小时字节。末尾的 N 是主机发出的 NACK。这里看不到方波输出引脚。"};
}
function lcd(data){
    const edges=[];
    for(let i=1;i<data.length;i++){
        if((data[i-1]&8) && !(data[i]&8)){
            demand(!(data[i]&4),"出现不支持的读周期");
            edges.push({i,n:data[i]>>>4,rs:(data[i]>>>1)&1});
        }
    }
    demand(edges.length>=8 && edges.length%2===0 &&
        edges.slice(0,4).map(e=>e.n).join(",")==="3,3,3,2","未检测到四位接口的初始化序列");
    const writes=[],commands=[];
    for(let i=4;i<edges.length;i+=2){
        const a=edges[i],b=edges[i+1];
        demand(a.rs===b.rs,"同一字节内出现了不同的 RS");
        const entry={hi:a,lo:b,code:(a.n<<4)|b.n};
        (a.rs?writes:commands).push(entry);
    }
    const text=writes.map(w=>w.code>=32 && w.code<127?String.fromCharCode(w.code):"·").join("");
    const first=writes[0],pos=edges.indexOf(first.hi);
    const byte=first.code;
    let lo=first.hi.i-1, hi=first.lo.i+1;
    while(lo>1 && (data[lo]&8))lo--;
    const pad=Math.max(2,Math.floor((hi-lo)/10));
    return {edges,writes,commands,text,result:text,byte,label:"首个数据字节",
        seq:writes.slice(0,9).map(e=>hex(e.code)).join("  "),
        pins:[["E",3],["RS",1],["D7",7],["D6",6],["D5",5],["D4",4]],low:lo-pad,high:hi+pad,
        markers:[[first.hi.i,"0x"+hex(first.hi.n).slice(-1),true],[first.lo.i,"0x"+hex(first.lo.n).slice(-1),true]],
        valueBits:bits(byte),bit:null,target:first.hi.i,
        explain:"E 线上第 "+(pos+1)+" 次和第 "+(pos+2)+" 次下降沿传来高、低各四位。拼成 0x"+hex(byte)+"，对应字母 "+text[0]+"。",
        detail:"先跳过 3、3、3、2 四个初始化半字节。只拼接 RS 为 1 的数据写入，保留顺序和重复写入。这里没有重建屏幕行列。"};
}
function spi(data){
    const frames=[]; let open;
    for(let i=0;i<=data.length;i++){
        const active=i<data.length && !(data[i]&8);
        if(active && !open)open={start:i,edges:[],mosi:[],miso:[]};
        if(!active && open){open.end=i;frames.push(open);open=null;}
        if(active && i && !(data[i-1]&1) && (data[i]&1))open.edges.push(i);
    }
    for(const f of frames){
        demand(f.edges.length===56,"SPI 帧长度不同于七字节格式");
        for(let j=0;j<f.edges.length;j+=8){
            for(const [name,bit] of [["mosi",1],["miso",2]]){
                let x=0;
                for(const i of f.edges.slice(j,j+8))x=x*2+((data[i]>>>bit)&1);
                f[name].push(x);
            }
        }
        demand(f.mosi[0]===0xf2,"帧首没有 ADXL345 多字节读命令");
        f.xyz=[1,3,5].map(i=>signed(f.miso[i],f.miso[i+1]));
    }
    demand(frames.length===3,"预期三次片选");
    const last=frames[2],prev=frames[1];
    const delta=last.xyz.map((n,i)=>n-prev.xyz[i]);
    const byte=last.miso[3],r=last.edges.slice(24,32);
    return {frames,result:last.xyz.join("  /  "),byte,label:"第三帧 Y 低字节",
        seq:last.miso.slice(1).map(hex).join("  "),
        pins:[["CLK",0],["MISO",2],["MOSI",1],["CS#",3]],
        low:r[0]-3,high:r[7]+4,markers:r.map((i,j)=>[i,String((data[i]>>2)&1),j===7]),
        valueBits:bits(byte),bit:0,target:r[7],
        explain:"与前一帧相比，X、Y、Z 三个寄存器原始值分别变化 "+delta.map(d=>d>0?"+"+d:String(d)).join("、")+"。",
        detail:"主机发出 F2，从 0x32 连读六个字节。按低字节在先组合三个有符号原始字。未取得量程和对齐设置，不能换算成 g。"};
}
const analyzers={rtc:clock,lcd,spi};
function decode(kind,data) {return analyzers[kind](data);}
function prepare(kind,original,edit,full){
    const data=Uint8Array.from(original),parsed=decode(kind,data);
    if(edit && kind==="lcd"){
        demand(/^[A-Z]$/.test(edit),"请输入一个大写字母");
        const w=parsed.writes[0],code=edit.charCodeAt(0);
        for(const [e,n] of [[w.hi,code>>>4],[w.lo,code&15]]){
            let a=e.i-1;
            while(a>0 && (data[a]&8))a--;
            if((data[a]>>>4)!==e.n)a++;
            let b=e.i;
            while(b+1<data.length && !(data[b+1]&8) && (data[b+1]>>>4)===e.n)b++;
            for(let i=a;i<=b;i++)data[i]=(data[i]&15)|(n<<4);
        }
    }else if(edit){
        const target=parsed.target;
        const mask=kind==="rtc"?2:4;
        demand((data[target]&1) && !(data[target-1]&1),"输入中缺少期望的时钟上升沿");
        let end=target;
        while(end<data.length && data[end]&1)end++;
        for(let i=target-1;i<end;i++)data[i]^=mask;
    }
    const diff=data.reduce((a,x,i)=>a+(x!==original[i]),0);
    const indices=[];
    for(let i=0;i<data.length;i++){
        if(full || kind==="rtc" || i===0 || i===data.length-1 ||
           data[i]!==data[i-1] || data[i]!==data[i+1])indices.push(i);
    }
    const sample=Uint8Array.from(indices,i=>data[i]);
    const view=decode(kind,sample);
    const all=decode(kind,data);
    demand(view.result===all.result && view.seq===all.seq,"简化后解码发生变化，请使用完整片段");
    if(kind==="lcd")demand(view.edges.length===all.edges.length &&
        view.edges.every((e,i)=>indices[e.i]===all.edges[i].i && e.n===all.edges[i].n && e.rs===all.edges[i].rs),
        "液晶锁存位置发生变化");
    if(kind==="spi")demand(view.frames.every((f,i)=>f.edges.every((e,j)=>indices[e]===all.frames[i].edges[j]) &&
        f.mosi.join()===all.frames[i].mosi.join() && f.miso.join()===all.frames[i].miso.join()),"SPI 时钟位置或数据发生变化");
    const divisor=kind==="rtc"?24:kind==="lcd"?7:17;
    return {sample,indices,view,divisor,diff};
}
g.Reed8Cases=Object.freeze({decode,prepare,hex});
})(globalThis);
