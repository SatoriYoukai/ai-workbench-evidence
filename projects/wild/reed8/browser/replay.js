// Packaged with the compiled CXXRTL model by browser/build.py.
(function (g) {
"use strict";
const image = "__WASM_B64__";
const pause = () => new Promise(resolve => setTimeout(resolve, 0));
const word16 = n => [n & 255, (n >> 8) & 255];
function check(packet) {
    let a = 0, b = 0;
    for (const x of packet) { a=(a+x)&255; b=(b+a)&255; }
    return [a,b];
}
function packet(op, params) {
    const a = [0x52,0x38,op.charCodeAt(0),...(params || Array(8).fill(0))];
    return [...a,...check(a)];
}
function requireState(ok, problem) { if (!ok) throw Error(problem); }

async function replay(input, divisor=24, notice=()=>{}) {
    const data = Uint8Array.from(input);
    const n = data.length;
    requireState(n>0 && n<=65536, "采样长度应在 1 到 65,536 之间");
    requireState(Number.isInteger(divisor) && divisor>=1 && divisor<=65536,
        "时钟分频值应为 1 到 65,536 之间的整数");
    requireState(n*divisor <= 120000000, "波形超过 10 秒模拟时长，请截短片段或提高采样率");
    const report = (stage,progress) => notice({stage,progress});
    report("加载处理器与固件", 0);
    const bytes=Uint8Array.from(atob(image), ch=>ch.charCodeAt(0));
    const noIO = () => 8;
    const imports={
        wasi_snapshot_preview1:{
            fd_write:noIO, fd_seek:noIO, fd_close:noIO, fd_read:noIO,
            fd_fdstat_get:noIO, environ_get:noIO, environ_sizes_get:noIO, poll_oneoff:noIO,
            proc_exit: code=>{throw Error("WASI exit "+code);}
        }
    };
    const {instance} = await WebAssembly.instantiate(bytes,imports);
    const m=instance.exports;
    if (m._initialize) m._initialize();
    const bitClocks=104;
    let probes=data[0], txBytes=0, rxBytes=0;
    const messages=["","串口起始位异常","串口停止位异常","串口缓冲区溢出","处理器进入陷阱"];
    function advance(ticks, rx=1, reset=0) {
        const error=m.advance(ticks,rx,probes,reset);
        if (error) throw Error(messages[error]||"RTL 错误");
    }
    function send(op, params) {
        requireState(m.rx_size()===0,"命令前收到意外字节");
        const p=packet(op,params);
        for(const byte of p) {
            advance(bitClocks,0);
            for (let i=0;i<8;i++) advance(bitClocks,(byte >> i)&1);
            advance(bitClocks,1);
        }
        txBytes+=p.length;
    }
    async function receive(op,len) {
        const needed = len + 10;
        const deadline = m.cycle_count()+300000+3000*needed;
        let loops=0;
        while(m.rx_size()<needed) {
            requireState(m.cycle_count()<deadline,"等待串口响应超时 · "+op);
            advance(Math.min(16384, 1024*(needed-m.rx_size())));
            if (++loops%3===0) {
                if(op==="R") report("串口回传",0.48+0.5*m.rx_size()/needed);
                await pause();
            }
        }
        requireState(m.rx_size()===needed,"设备响应长度异常");
        const response=new Uint8Array(m.memory.buffer,m.rx_pointer(),needed).slice();
        const size=new DataView(response.buffer).getUint32(4,true);
        const [a,b]=check(response.subarray(0,-2));
        requireState(response[0]===82 && response[1]===56 && response[2]===op.charCodeAt(0),
            "设备响应与命令不符");
        requireState(response[3]===0 && size===len,"设备未接受命令 · "+op);
        requireState(a===response[needed-2] && b===response[needed-1],"串口帧校验失败");
        rxBytes+=needed;
        m.consume();
        advance(128);
        return response.slice(8,-2);
    }
    // Extend the initial steady level until the board has acknowledged ARM.
    // Align the first changed sample to a trigger on its lowest changed bit.
    let trigger=0, mask=1;
    while(trigger<n && data[trigger]===data[0]) trigger++;
    if(trigger===n) {
        // A constant input has no edge. Supply one preamble transition outside
        // the requested window, then replay the original level for N samples.
        probes=data[0]^1;
        trigger=0;
    } else {
        const changed=data[trigger]^data[0];
        mask=changed & -changed;
    }
    advance(64,1,1);
    advance(4096);
    send("I");
    const deviceId=new TextDecoder().decode(await receive("I",22));
    requireState(deviceId==="REED8/1 12000000 65536","固件身份不符");
    report("设置采样与触发",0.1);
    await pause();
    send("E",[...word16(divisor-1),...word16(n-1),...word16(trigger),mask,data[trigger]&mask]);
    await receive("E",0);
    // At the longest periods the entire serial acknowledgement may be
    // shorter than a sampling interval. Establish a real preceding sample.
    advance(divisor+4);
    let untilYield=0;
    for(let i=0;i<n;i++) {
        probes=data[i];
        advance(divisor);
        untilYield+=divisor;
        if(untilYield>=49152) {
            untilYield=0;
            report("向探针送入波形",0.15+0.3*(i+1)/n);
            await pause();
        }
    }
    advance(divisor+16);
    send("S");
    const status=await receive("S",1);
    requireState((status[0]&7)===6,"采集未触发或窗口尚未结束");
    report("串口回传",0.48);
    await pause();
    send("R");
    const result=await receive("R",n);
    let mismatch=0;
    for(let i=0;i<n;i++) if(data[i]!==result[i]) mismatch++;
    report("逐字节比对完成",1);
    return {data:result,cycles:m.cycle_count(),txBytes,rxBytes,mismatch,trigger,deviceId};
}
g.Reed8RTL=Object.freeze({replay});
})(globalThis);
