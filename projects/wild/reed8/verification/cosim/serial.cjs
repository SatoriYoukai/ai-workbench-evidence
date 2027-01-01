#!/usr/bin/env node
// A line-oriented, cycle-controlled serial adapter for the production Python
// client. No command parser, simulated sensor or byte loopback in this bridge.
"use strict";
const fs=require('node:fs');
const readline=require('node:readline');
const assert=require('node:assert/strict');
const stubs=()=>8;
const imp={wasi_snapshot_preview1:{
    fd_write:stubs,fd_seek:stubs,fd_close:stubs,fd_read:stubs,fd_fdstat_get:stubs,
    environ_get:stubs,environ_sizes_get:stubs,poll_oneoff:stubs,
    proc_exit:n=>{throw Error("WASI exit "+n)}
}};
const dut=new WebAssembly.Instance(new WebAssembly.Module(fs.readFileSync(process.argv[2])),imp).exports;
if(dut._initialize)dut._initialize();
let probes=255;
let pending=Buffer.alloc(0);
const count=()=>dut.cycle_count()>>>0;
function ticks(n,level=1,reset=0) {
    assert(Number.isSafeInteger(n)&&n>=0&&n<=5000000);
    const err=dut.advance(n,level,probes,reset);
    if(err)throw Error("Simulator error "+err+" at clock "+count());
}
function drain(){
    const n=dut.rx_size();
    if(n) {
        const view=new Uint8Array(dut.memory.buffer,dut.rx_pointer(),n);
        pending=Buffer.concat([pending,Buffer.from(view)]);
        dut.consume();
    }
}
function write(bytes,clocks,stop) {
    // Idle line after every 8N1 frame. A deliberately bad stop bit is supported.
    assert(clocks>=100 && clocks<=108);
    for(const b of bytes) {
        ticks(clocks,0);
        for(let i=0;i<8;i++)ticks(clocks,(b>>>i)&1);
        ticks(clocks,stop);
    }
}
function read(n){
    assert(Number.isSafeInteger(n)&&n>0&&n<=65546);
    const limit=count()+300000+n*2400;
    drain();
    while(pending.length<n) {
        if(count()>=limit)throw Error("No device response by cycle "+count());
        ticks(Math.min(8192,1040*(n-pending.length)));
        drain();
    }
    const part=pending.subarray(0,n);
    pending=pending.subarray(n);
    return part.toString('hex');
}
async function main(){
    const lines=readline.createInterface({input:process.stdin,crlfDelay:Infinity});
    for await(const line of lines){
        const req=JSON.parse(line);
        let r=null;
        if(req.cmd==='write')write(Buffer.from(req.data,'hex'),req.clocks??104,req.stop??1);
        else if(req.cmd==='read') r=read(req.size);
        else if(req.cmd==='advance') {
            if(req.probes!==undefined)probes=req.probes;
            ticks(req.n,1,req.reset||0);
        } else if(req.cmd==='wave') {
            for(const x of Buffer.from(req.data,'hex')){probes=x;ticks(req.div);}
        } else if(req.cmd!=='pending')throw Error('Unknown adapter request');
        drain();
        console.log(JSON.stringify({data:r,cycles:count(),pending:pending.length}));
    }
}
main().catch(e=>{console.error(e);process.exitCode=1;});
