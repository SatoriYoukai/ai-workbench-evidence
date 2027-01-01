#!/usr/bin/env node
// Run the same embedded simulator used by a browser, with independent input data.
const fs = require("node:fs"), path = require("node:path"), assert = require("node:assert/strict");
require(path.resolve(process.argv[2] || path.join(__dirname,"../lab/rtl.js")));
const records=[];
let state=0x5211383;
const random=()=>{state=(Math.imul(1664525,state)+1013904223)>>>0;return state>>>24;};
const rtc=fs.readFileSync(path.join(__dirname,"../examples/rtc.bin"));
const cases=[
    ["RTC",rtc,24],
    ["all low",new Uint8Array(1),1],
    ["all high",new Uint8Array(15).fill(255),12],
    ["last eligible sample",Uint8Array.from([1,1,1,1,1,129]),3],
    ["pseudorandom",Uint8Array.from({length:513},random),1],
    ["maximum divisor",Uint8Array.from([220,31,90]),65536],
    ["single slow sample",Uint8Array.from([17]),65536],
];
if (process.argv.includes("--full")) cases.push(["full depth",Uint8Array.from({length:65536},random),1]);
(async()=>{
    for(const [name,source,divisor] of cases) {
        const original=Buffer.from(source);
        let last=0;
        const result=await Reed8RTL.replay(source,divisor,({progress})=>{
            assert(progress>=last && progress<=1);
            last=progress;
        });
        assert.equal(last,1);
        assert.equal(result.mismatch,0);
        assert.equal(result.txBytes,4*13);
        assert.equal(result.rxBytes,32+10+11+10+source.length);
        assert.deepEqual(Buffer.from(result.data),original);
        assert.deepEqual(Buffer.from(source),original);
        if(name==="RTC") assert.equal(result.trigger,10);
        const {data,...summary}=result;
        records.push({name,divisor,samples:source.length,...summary});
    }
    for(const [input,d] of [[[],1],[[0],0],[[0],1.5],[[0],65537],[new Uint8Array(65537),1]]) {
        await assert.rejects(Reed8RTL.replay(input,d));
    }
    console.log(JSON.stringify({simulations:records,rejectedInvalidCases:5},null,2));
})().catch(e=>{console.error(e);process.exitCode=1;});
