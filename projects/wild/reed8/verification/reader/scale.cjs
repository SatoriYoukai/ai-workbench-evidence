'use strict'
const run=require('./run.cjs')
const assert=require('node:assert/strict')
run(async({view,obs})=>{
 const p=await view(390,844)
 p.setDefaultTimeout(10000)
 const btn=name=>p.getByRole('button',{name})
 const lab=p.frameLocator('iframe:visible')
 const inner=name=>lab.getByRole('button',{name})
 obs.viewports=[]
 for(const width of [320,360,390]){
  await p.setViewportSize({width,height:width===320?568:844})
  const state=await p.evaluate(()=>[innerWidth,document.documentElement.scrollWidth])
  obs.viewports.push(state)
  assert.equal(state[0],state[1])
 }
 await btn(/加速度计/).tap()
 await btn(/翻转.*Y/).tap()
 await btn(/运行并回读/).tap()
 await btn(/在波形台/).tap()
 await inner(/帧 3.*Y lo/).tap()
 await p.waitForTimeout(480)
 const chart=await lab.getByRole('main').innerText()
 obs.touchPosition=chart.split('\n').slice(0,6)
 assert.match(chart,/A:\s*#558\s/)
 assert.match(chart,/B:\s*#586\s/)
 await p.screenshot({path:obs.sha256.slice(0,8)+'-phone-spi.png'})
 obs.rateInput=await lab.getByRole('spinbutton').evaluateAll(els=>els.map(e=>({
  value:e.value,width:e.clientWidth,content:e.scrollWidth,step:e.step,valid:e.validity.valid,message:e.validationMessage
 })))
 const scale=async()=>({
  name:(await lab.getByRole('banner').innerText()).split('\n')[2],
  notices:(await lab.locator('body').innerText()).split('\n').filter(t=>/本次回读|上次信号实验|设定标尺一致|仿真采样率为|回读时|原始标尺|标尺|分频|上次回读|下次仿真/.test(t))
 })
 obs.labWidths=[]
 for(const width of [320,360,390]){
  await p.setViewportSize({width,height:width===320?568:844})
  await lab.getByRole('banner').evaluate(el=>el.scrollIntoView({block:'start',behavior:'instant'}))
  const state=await lab.locator('body').evaluate(b=>[innerWidth,document.documentElement.scrollWidth,b.scrollWidth])
  obs.labWidths.push(state)
  if(width!==360)await p.screenshot({path:obs.sha256.slice(0,8)+'-scale-'+width+'.png'})
  assert.equal(state[0],state[1])
 }
 obs.initial=await scale()
 const menu=lab.getByRole('combobox',{name:/预设采样率/})
 if(await menu.isEnabled()){
  await menu.selectOption({label:'100 kHz'})
  obs.rescaled=await scale()
  await p.screenshot({path:obs.sha256.slice(0,8)+'-rescale.png'})
 }
 assert.deepEqual(obs.external,[])
 assert.deepEqual(obs.errors,[])
 obs.outcome='recorded (inspect validity and clock provenance after scale change)'
})
