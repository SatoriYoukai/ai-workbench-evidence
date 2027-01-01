'use strict';
// Standalone black-box runner. No reads of the product beyond require().
const fs = require('node:fs');
const path = require('node:path');
const {createHash} = require('node:crypto');
const {isDeepStrictEqual} = require('node:util');
const check = require('node:assert/strict');
const hash = x => createHash('sha256').update(x).digest('hex');
const read = p => fs.readFileSync(path.join(__dirname,p));
const seal = '0c7b4d355335a2670370750fb7ea314eb8afe26023f38f193c0002ea26610e71';
const unseal = () => {
  const proof=read('commitment.json');
  check.equal(hash(proof),seal,'commitment changed');
  for (const [name,digest] of Object.entries(JSON.parse(proof).sha256)) check.equal(hash(read(name)),digest,name);
  return JSON.parse(read('manifest.json'));
};
const save = (p,x) => fs.writeFileSync(p, typeof x==='string' || Buffer.isBuffer(x) ? x :
    JSON.stringify(x,(key,val)=>typeof val==='bigint'?String(val):val,2)+'\n', {flag:'wx'});
function lcd(a,oracle) {
  let edges=[], text='';
  for(let i=1;i<a.length;i++) if((a[i-1]&8)&&!(a[i]&8)) edges.push([i,(a[i]&2)/2,a[i]>>>4]);
  for(let i=4;i+1<edges.length;i+=2)
    if(edges[i][1]) text+=String.fromCharCode(edges[i][2]*16+edges[i+1][2]);
  return {edges,text,match:isDeepStrictEqual(edges,oracle.edges)&&text===oracle.text};
}
function spi(a,oracle) {
  let frames=[], f=null, byte=0, reply=0;
  const hex=x=>x.toString(16).padStart(2,'0');
  for(let i=0;i<=a.length;i++) {
    const enabled=i<a.length&&!(a[i]&8);
    if(enabled&&!f) f={start:i,edges:[],mosi:'',miso:''};
    if(!enabled&&f) {
      f.end=i;
      frames.push(f);
      f=null;
    }
    if(enabled&&i>0&&!(a[i-1]&1)&&(a[i]&1)) {
      f.edges.push(i);
      byte=byte*2+((a[i]>>1)&1);
      reply=reply*2+((a[i]>>2)&1);
      if(f.edges.length%8===0) {
        f.mosi+=hex(byte);
        f.miso+=hex(reply);
        byte=reply=0;
      }
    }
  }
  return {frames,match:isDeepStrictEqual(frames,oracle)};
}
const describe = err=>({name:err?.name||'Error',message:String(err?.message??err)});
async function run() {
  const m=unseal();
  const product=process.argv[2] ? path.resolve(process.argv[2]) : path.join(__dirname,'../../lab/rtl.js');
  require(product);
  const api=globalThis.Reed8RTL;
  check.equal(typeof api?.replay,'function','Expected the Reed8RTL.replay global');
  const name=process.argv[3]||('run-'+new Date().toISOString().replace(/[:.]/g,'-'));
  check.match(name,/^[a-zA-Z0-9_-]+$/);
  const out=path.join(__dirname,name);
  fs.mkdirSync(out);
  const report={seal,runnerHash:hash(read('run.cjs')),node:process.version,platform:process.platform,arch:process.arch,
    start:new Date().toISOString(),runs:[],probes:[]};
  const meta=r=>Object.fromEntries(['cycles','txBytes','rxBytes','mismatch','trigger','deviceId'].map(k=>
    [k,r[k]===undefined?{missing:true}:r[k]]));
  const label=(i,id)=>String(i+1).padStart(2,'0')+'-'+id;
  for(const [i,test] of m.runs.entries()) {
    const {n,divisor,offset,id}=test, expected=read('inputs/'+id+'.bin');
    check.equal(expected.length,n);
    const backing=new Uint8Array(offset ? n+offset+17 : n);
    backing.fill(0x5e);
    backing.set(expected,offset);
    const before=Buffer.from(backing), arg=backing.subarray(offset,offset+n);
    const row={...test,label:label(i,id),expectedHash:hash(expected),match:false};
    const start=performance.now();
    try {
      const r=await api.replay(arg,divisor);
      row.elapsedMs=+(performance.now()-start).toFixed(2);
      row.meta=meta(r);
      const a=r.data;
      row.returnType=a?.constructor?.name;
      row.sameBuffer=!!a?.buffer&&a.buffer===arg.buffer;
      row.gotLength=a.length;
      row.diffCount=0;
      row.firstDifference=null;
      for(let j=0;j<Math.max(a.length,n);j++) if(a[j]!==expected[j]) {
        row.diffCount++;
        if(row.firstDifference===null) row.firstDifference={at:j,got:a[j]??null,expected:expected[j]??null};
      }
      const raw=Buffer.from(a);
      row.gotHash=hash(raw);
      save(path.join(out,row.label+'.bin'),raw);
      if(id==='spi'||id==='lcd') {
        const decoded=id==='spi'?spi(raw,m.oracle.spi):lcd(raw,m.oracle.lcd);
        save(path.join(out,row.label+'.json'),decoded);
        row.decodedMatch=decoded.match;
      }
      row.match=a.length===n&&row.diffCount===0&&row.expectedHash===row.gotHash&&row.decodedMatch!==false;
    } catch(err) {
      row.error=describe(err);
    }
    row.unchanged=before.equals(Buffer.from(backing));
    report.runs.push(row);
    save(path.join(out,row.label+'.result.json'),row);
    console.log(row.label,row.match?'OK':'FAIL',row.diffCount,row.meta,row.error||'');
  }
  for(const test of m.probes) {
    const row={...test};
    try {
      const v=test.id==='empty'?new Uint8Array():new Uint8Array([128]);
      const r=await api.replay(v,test.divisor);
      row.rejected=false;
      row.meta=meta(r);
      row.length=r.data?.length;
    } catch(err) {
      row.rejected=true;
      row.error=describe(err);
    }
    report.probes.push(row);
    console.log('probe',row);
  }
  unseal();
  report.end=new Date().toISOString();
  report.totalPoints=report.runs.reduce((n,r)=>n+r.n,0);
  report.passed=report.runs.filter(r=>r.match).length;
  save(path.join(out,'report.json'),report);
  console.log(name,report.passed+'/'+report.runs.length,report.totalPoints,hash(read(name+'/report.json')));
  if(report.passed!==report.runs.length) process.exitCode=1;
}
run().catch(err=>{console.error(describe(err));process.exitCode=2});
