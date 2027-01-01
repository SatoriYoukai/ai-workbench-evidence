'use strict'
const fs=require('node:fs')
const assert=require('node:assert/strict')
const run=require('./run.cjs')
const button=(p,name)=>p.getByRole('button',{name})
const switchPage=async(p,name,expect)=>{
 await button(p,name).click()
 await expect.waitFor({timeout:12000})
}
const dim=p=>p.locator('body').evaluate(body=>({
 width:innerWidth,scrollWidth:document.documentElement.scrollWidth,
 height:innerHeight,scrollHeight:document.documentElement.scrollHeight,
 top:body.innerText.split('\n').slice(0,4)
}))
const dl=async(p,b)=>{
 const [d]=await Promise.all([p.waitForEvent('download',{timeout:10000}),b.click()])
 return {name:d.suggestedFilename(),bytes:fs.readFileSync(await d.path())}
}
const upload=async(p,f,bytes,name)=>{
 const [chooser]=await Promise.all([p.waitForEvent('filechooser'),button(f,/导入.*bin/).click()])
 await chooser.setFiles({name,mimeType:'application/octet-stream',buffer:bytes})
 await f.getByText(name,{exact:false}).first().waitFor()
}
run(async({view,obs})=>{
 const desktop=await view()
 const main=desktop.getByRole('main')
 const b=n=>button(desktop,n)
 desktop.setDefaultTimeout(12000)
 obs.desktop=await dim(desktop)
 obs.desktop.editBounds=await b(/SQWE.*1/).boundingBox()
 obs.desktop.runBounds=await b(/运行电路并回读/).boundingBox()
 await b(/SQWE.*1/).click()
 await b(/运行电路并回读/).click()
 await b(/保存本次记录/).waitFor()
 obs.desktop.editValue=(await main.innerText()).includes('0x13')
 obs.desktop.resultActions=await main.getByRole('button').allInnerTexts()
 const frame=desktop.frameLocator('iframe:visible')
 const waveControl=button(frame,/导入.*bin/)
 const action=b(/检查.*回读|分析.*回读|回读.*波形|波形.*回读|查看.*回读|波形台.*本次/)
 const linked=await action.count()===1
 if(linked){await action.click();await waveControl.waitFor()}
 else await switchPage(desktop,/^波形分析$/,waveControl)
 obs.fromEditedRtc={usedDirectAction:linked,...await dim(frame)}
 obs.fromEditedRtc.control=await frame.getByRole('row').filter({hasText:/0x07.*控制/}).allInnerTexts()
 const test=Buffer.from([2,2,2,4,8,16,32,64,128,0,255])
 await upload(desktop,frame,test,'reader-probe.bin')
 obs.importBefore=await dim(frame)
 await button(frame,/运行.*仿真回放/).click()
 await frame.getByText(/11\s*\/\s*11\s*B/).first().waitFor()
 const region=await frame.locator('body').innerText()
 assert.ok(/采样\s*#3/.test(region),'first altered sample must be 3')
 obs.importChecks=region.split('\n').filter(l=>/读取|11\s*\/\s*11|采样\s*#3|文件采样率|标尺一致/.test(l))
 await button(frame,/切换查看回放数据/).click()
 obs.viewReturned=await dim(frame)
 obs.exportOptions=(await frame.getByRole('button').allInnerTexts()).filter(t=>/导出|保存|下载/.test(t))
 const inspections=obs.exportOptions.filter(s=>/bin|回读数据/i.test(s))
 obs.savedData=[]
 for (const name of inspections){
  const back=await dl(desktop,frame.getByRole('button',{name,exact:true}))
  obs.savedData.push({name,file:back.name,bytes:back.bytes.length,matches:back.bytes.equals(test)})
  assert.ok(back.bytes.equals(test))
 }
 const csv=button(frame,/CSV/).first()
 if (await csv.count()&&await csv.isEnabled()){
  const result=await dl(desktop,csv)
  obs.csv={filename:result.name,lines:result.bytes.toString('utf8').trim().split('\n').length}
 }
 await switchPage(desktop,/^验证记录$/,b(/逐位检查时钟录制|检查.*时钟.*录制|打开.*时钟|原始时钟录制.*波形台/))
 desktop.on('dialog',async dialog=>{obs.dialog=dialog.message();await dialog.accept()})
 await b(/逐位检查时钟录制|检查.*时钟.*录制|打开.*时钟|原始时钟录制.*波形台/).click()
 await waveControl.waitFor()
 await desktop.waitForTimeout(250)
 obs.fromProofRtc={...await dim(frame),control:await frame.getByRole('row').filter({hasText:/0x07.*控制/}).allInnerTexts()}
 await desktop.context().close()
 const mobile=await view(390,844)
 mobile.setDefaultTimeout(12000)
 obs.phone=await dim(mobile)
 obs.phone.visibleSimulationNotice=await mobile.getByText(/未上板|未在实体|未接实板/).evaluateAll(nodes=>nodes.some(el=>{const r=el.getBoundingClientRect();return r.height>0&&r.bottom>0&&r.top<innerHeight}))
 await button(mobile,/液晶屏/).tap()
 await mobile.getByRole('combobox').selectOption({label:'Z'})
 obs.phone.editLabel=(await mobile.getByRole('main').innerText()).split('\n').filter(t=>/586|283|30,907|修改|改动|源片段/.test(t))
 await mobile.screenshot({path:obs.sha256.slice(0,8)+'-edit.png'})
 const sticky=button(mobile,/运行并回读|回读.*283/)
 await (await sticky.count()===1?sticky:button(mobile,/运行电路并回读/)).tap()
 await button(mobile,/保存本次记录/).waitFor()
 await mobile.waitForTimeout(520)
 obs.phone.readback=(await mobile.getByRole('main').innerText()).split('\n').filter(t=>/Zello|逐字节相同/.test(t))
 assert.equal(obs.phone.readback.filter(t=>t.includes('Zello')).length,2)
 await mobile.screenshot({path:obs.sha256.slice(0,8)+'-result.png'})
 const sub=mobile.frameLocator('iframe:visible')
 for(const [name,entry] of [['波形分析',button(sub,/导入.*bin/)],['芯片布局',sub.getByRole('checkbox').first()],['验证记录',mobile.getByRole('main')]]){
  await switchPage(mobile,new RegExp('^'+name+'$'),entry)
  obs.phone[name]=await dim(name==='验证记录'?mobile:sub)
  assert.equal(obs.phone[name].scrollWidth,obs.phone[name].width)
 }
 await mobile.context().close()
 assert.deepEqual(obs.external,[])
 assert.deepEqual(obs.errors,[])
 obs.outcome='recorded (inspect navigation, labels and saved data)'
})
