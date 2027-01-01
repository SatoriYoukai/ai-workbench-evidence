const path=require('node:path')
const fs=require('node:fs')
const {pathToFileURL}=require('node:url')
const {createHash}=require('node:crypto')
const { chromium } = require(process.env.PW_CORE || 'playwright-core')
const file=path.resolve(process.env.REED8_FILE||path.join(__dirname,'../../../Reed8.html'))
const hash=()=>createHash('sha256').update(fs.readFileSync(file)).digest('hex')
module.exports=async function run(test){
 const browser=await chromium.launch({channel:'chrome',headless:true,args:['--disable-background-networking','--disable-sync','--disable-extensions','--no-first-run','--disable-component-update']})
 const obs={engine:browser.version(),file:path.basename(file),sha256:hash(),external:[],errors:[],pageNotes:[]}
 const view=async(width=1366,height=768,isMobile=width<=500)=>{
  const context=await browser.newContext({offline:true,serviceWorkers:'block',locale:'zh-CN',hasTouch:isMobile,isMobile,viewport:{width,height}})
  await context.route(/^https?:/i,async(route)=>{obs.external.push(route.request().url());await route.abort()})
  const page=await context.newPage()
  page.setDefaultTimeout(4000)
  page.on('pageerror',e=>obs.errors.push(String(e)))
  page.on('console',msg=>{if(['warning','error'].includes(msg.type()))obs.pageNotes.push([msg.type(),msg.text().slice(0,200)])})
  await page.goto(pathToFileURL(file).href)
  return page
 }
 try{await test({file,view,obs,browser})}catch(e){console.error(e);process.exitCode=1}finally{await browser.close();obs.sameFile=obs.sha256===hash();console.log(JSON.stringify(obs,null,2))}
}
