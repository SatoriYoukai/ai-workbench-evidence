'use strict'
const fs=require('node:fs')
const assert=require('node:assert/strict')
const run=require('./run.cjs')
const sha=b=>require('node:crypto').createHash('sha256').update(b).digest('hex')
async function save(p,button){
 const [dl]=await Promise.all([p.waitForEvent('download'),button.click()])
 return fs.readFileSync(await dl.path())
}
function checkTags(kind,raw,source,labels) {
 const edges=[]
 for(let j=1;j<raw.length;j++) {
  const lcd=(raw[j-1]&8)&&!(raw[j]&8)
  const spi=!(raw[j-1]&1)&&!!(raw[j]&1)&&!(raw[j]&8)
  if(kind==='lcd'?lcd:spi)edges.push(j)
 }
 if(kind==='lcd')edges.splice(0,4)
 const grouping=kind==='lcd'?2:8
 assert.equal(edges.length,labels.length*grouping)
 assert.equal(labels.length,kind==='lcd'?32:21)
 return labels.map((text,i)=>{
  const parsed=/0x([0-9A-Fa-f]+).*?#(\d+)\s*[–-]\s*(\d+)\s*\((\d+)\s*[–-]\s*(\d+)\)/.exec(text)
  assert.ok(parsed,text)
  const slots=edges.slice(i*grouping,(i+1)*grouping)
  const a=slots[0], b=slots.at(-1)
  const value=kind==='lcd'?(raw[a]&240)+(raw[b]>>4):slots.reduce((n,t)=>n*2+((raw[t]>>(i%7===0?1:2))&1),0)
  assert.deepEqual([parseInt(parsed[1],16),...parsed.slice(2).map(Number)],[value,a,b,source[a],source[b]],text)
  if(kind==='lcd')assert.equal(text.startsWith('数据'),!!(raw[a]&2))
  return {a,b}
 })
}
run(async({view,obs})=>{
 const p=await view()
 p.setDefaultTimeout(10000)
 const top=name=>p.getByRole('button',{name}),lab=p.frameLocator('iframe:visible')
 const action=name=>lab.getByRole('button',{name})
 const data=Buffer.from([255,255,255,254,1,127,42,40,99,228,16,128,235,62,253])
 const file='reader-local.bin'
 const hdr=async()=>lab.getByRole('banner').innerText()
 await top(/用自己的/).click()
 const [chooser]=await Promise.all([p.waitForEvent('filechooser'),action(/导入 .bin/).click()])
 await chooser.setFiles({name:file,mimeType:'application/octet-stream',buffer:data})
 await lab.getByText(/reader-local/).first().waitFor()
 await lab.getByRole('combobox',{name:/预设采样率/}).selectOption({label:'2 MHz'})
 obs.import=await hdr().then(t=>t.split('\n')[2])
 obs.recovered=[]
 const restore=async(stage)=>{
  await action(/恢复上次导入/).click()
  const title=(await hdr()).split('\n')[2]
  const saved=await save(p,action(/保存波形/))
  const restored={stage,title,sameBytes:data.equals(saved)}
  obs.recovered.push(restored)
  assert.ok(restored.sameBytes)
  assert.ok(title.includes(file)&&/2\.000 MHz/.test(title))
 }
 await top(/^验证记录$/).click()
 await top(/原始时钟录制.*载入/).click()
 await lab.getByRole('row').filter({hasText:/0x07.*控制/}).waitFor()
 obs.proofControl=await lab.getByRole('row').filter({hasText:/0x07.*控制/}).innerText()
 assert.match(obs.proofControl,/0x03/)
 await restore('proof → RTC')
 for(const kind of ['lcd','spi']){
  await top(/^信号实验$/).click()
  await top(kind==='lcd'?/液晶屏/:/加速度计/).click()
  if(kind==='lcd')await p.getByRole('combobox').selectOption({label:'Z'})
  else await top(/翻转.*Y/).click()
  await top(/运行电路并回读/).click()
  const report=JSON.parse(await save(p,top(/保存本次记录/)))
  const raw=await save(p,top(/保存回读数据/))
  assert.ok(raw.equals(Buffer.from(report.received)))
  await top(/^波形分析$/).click()
  const tags=action(kind==='lcd'?/^(指令|数据) 0x/:/^帧 \d/)
  await tags.first().waitFor()
  const labels=await tags.allInnerTexts()
  const tagPositions=checkTags(kind,raw,report.sourceIndices,labels)
  const m=obs[kind]={title:(await hdr()).split('\n')[2],tagsVerified:labels.length,positions:[],divisor:await lab.getByRole('textbox',{name:/分频/}).inputValue()}
  assert.equal(+m.divisor,report.divisor)
  const labBytes=await save(p,action(/保存波形/))
  m.waveMatches=labBytes.equals(raw)
  m.sha256=sha(labBytes)
  assert.ok(m.waveMatches)
  for(const idx of [0,labels.length-1,kind==='lcd'?7:17]){
   await tags.nth(idx).click()
   const {a,b}=tagPositions[idx]
   const chart=await lab.getByRole('main').innerText()
   assert.match(chart,new RegExp('A:\\s*#'+a+'\\s'))
   assert.match(chart,new RegExp('B:\\s*#'+b+'\\s'))
   m.positions.push(labels[idx])
  }
  await action(/运行硬件仿真回放/).click()
  const back=await save(p,action(/保存回读/))
  m.replayMatches=raw.equals(back)
  assert.ok(m.replayMatches)
  await action(/切换查看回放数据/).click()
  checkTags(kind,back,report.sourceIndices,await tags.allInnerTexts())
  m.replayTagsVerified=labels.length
  await restore(kind+' → lab replay')
 }
 assert.deepEqual(obs.external,[])
 assert.deepEqual(obs.errors,[])
 obs.outcome='passed'
})
