'use strict'
const fs = require('node:fs')
const assert = require('node:assert/strict')
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
const run = require('./run.cjs')
const decode = require('./decode.cjs')
const buttons=(page,n)=>page.getByRole('button',{name:n})
async function download(p,control){
 const [d] = await Promise.all([p.waitForEvent('download',{timeout:10000}),control.click()])
 return fs.readFileSync(await d.path())
}
async function compiledModules(p){
 const dev=await p.context().newCDPSession(p)
 const pending=[]
 dev.on('Debugger.scriptParsed',ev=>{
  if(ev.scriptLanguage!=='WebAssembly')return
  pending.push(dev.send('Debugger.getScriptSource',{scriptId:ev.scriptId}).then(({bytecode})=>{
   const raw=Buffer.from(bytecode,'base64')
   return {size:raw.length,sha256:sha(raw)}
  }))
 })
 await dev.send('Debugger.enable')
 return async()=>{const modules=await Promise.all(pending);await dev.detach();return modules}
}
const probes=[
 ['rtc',/实时时钟/,/SQWE.*1/],
 ['lcd',/液晶屏/,null],
 ['spi',/加速度计/,/翻转.*Y/]
]
function decodeAndCheck(kind,bytes,report,edit) {
 const parsed=decode[kind](bytes)
 let expected
 if(kind==='rtc'){
  assert.deepEqual(parsed,{registers:'41396806020219'+(edit?'13':'03'),time:'20:39:41',sqwe:edit,rs:3})
  expected=parsed.time
 }
 if(kind==='lcd'){
  expected=(edit?'Z':'H')+'ello LCDcounter 0x000'
  assert.equal(parsed.text,expected)
 }
 if(kind==='spi'){
  assert.deepEqual(parsed[2],[-49,edit?235:234,-112])
  expected=parsed[2].join('/')
 }
 assert.ok(report.decoded.replace(/\s/g,'').includes(expected.replace(/\s/g,'')))
 return parsed
}
run(async({view,obs})=>{
 const p=await view()
 p.setDefaultTimeout(11000)
 const btn=n=>buttons(p,n)
 const readModules=await compiledModules(p)
 const raw={},expanded={},logs=obs.sessions=[]
 for(const [kind,select,editControl] of probes){
  await btn(select).click()
  for (const edit of [false,true]){
   if(edit){
    if(editControl)await btn(editControl).click()
    else await p.getByRole('combobox').selectOption({label:'Z'})
    assert.equal(await btn(/保存本次记录/).isVisible(),false,'Previous result must disappear on input edit')
   }
   await btn(/运行电路并回读/).click()
   await btn(/保存本次记录/).waitFor()
   const summary=JSON.parse(await download(p,btn(/保存本次记录/)))
   const bytes=await download(p,btn(/保存回读数据/))
   assert.equal(summary.kind,kind)
   assert.equal(summary.modified,edit)
   assert.ok(bytes.equals(Buffer.from(summary.received)),'Exported .bin differs from received[]')
   assert.ok(bytes.equals(Buffer.from(summary.input)),'Exported .bin differs from input[]')
   assert.equal(summary.independentMismatch,0)
   assert.equal(summary.uart.trigger,bytes.findIndex((b)=>b!==bytes[0]))
   assert.equal(summary.sourceIndices.length,bytes.length)
   assert.ok(summary.sourceIndices.every((n,j,a)=>Number.isInteger(n)&&n>=0&&n<summary.originalLength&&(!j||n>a[j-1])))
   const model=summary.model_sha256
   const notes={kind,edit,bytes:bytes.length,outputSha256:sha(bytes),trigger:summary.uart.trigger,model}
   if (edit&&raw[kind].length===bytes.length)notes.changedPositionsVsOriginal=bytes.reduce((n,b,j)=>n+Number(b!==raw[kind][j]),0)
   if (!edit)raw[kind]=bytes
   // Rebuild the implied source spans from the retained endpoints. This checks the
   // declared run-length mapping without requiring a second full-length simulation.
   const idx=summary.sourceIndices
   assert.equal(idx[0],0)
   assert.equal(idx.at(-1),summary.originalLength-1)
   const spans=Buffer.alloc(summary.originalLength)
   for (let j=0;j<bytes.length;j++) {
    const until=idx[j+1]??summary.originalLength
    if(until-idx[j]>1)assert.equal(bytes[j],bytes[j+1],'A gap must have identical endpoints')
    spans.fill(bytes[j],idx[j],until)
   }
   if(edit)notes.changedPositionsInReconstructedSegment=spans.reduce((n,b,j)=>n+Number(b!==expanded[kind][j]),0)
   else expanded[kind]=spans
   logs.push(notes)
   notes.fromPins=decodeAndCheck(kind,bytes,summary,edit)
   const visible=(await p.getByRole('main').innerText()).replace(/\s/g,'')
   assert.ok(visible.split(summary.decoded.replace(/\s/g,'')).length>=3,'Expected separate input preview and readback')
  }
  if(kind==='rtc'){
   obs.loaded=await readModules()
   assert.ok(obs.loaded.length)
  }
 }
 assert.ok(logs.every(l=>obs.loaded.some(m=>m.sha256===l.model)),'The recorded model differs from compiled bytes')
 await btn('验证记录').click()
 const record=JSON.parse(await download(p,btn('保存验证摘要')))
 obs.evidence={sections:Object.keys(record),digestMatches:JSON.stringify(record.model).includes(obs.loaded[0].sha256)}
 assert.ok(obs.evidence.digestMatches)
 await p.context().close()
 const unsupported=await view()
 await unsupported.addInitScript(()=>Object.defineProperty(globalThis,'WebAssembly',{configurable:true,value:undefined}))
 await unsupported.reload()
 await buttons(unsupported,/运行电路并回读/).click()
 await unsupported.waitForTimeout(300)
 obs.noWasm={shown:await unsupported.getByRole('status').allInnerTexts(),saveVisible:await buttons(unsupported,/保存本次记录/).isVisible()}
 assert.equal(obs.noWasm.saveVisible,false)
 assert.ok(!obs.noWasm.shown.join('').includes('逐字节相同'))
 assert.deepEqual(obs.external,[])
 assert.deepEqual(obs.errors,[])
 obs.outcome='passed'
})
