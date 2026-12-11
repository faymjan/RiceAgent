// Real Vue/browser audit with TEST ONLY HTTP fixtures. Never executes algorithms.
import { spawn } from 'node:child_process'
import { mkdir, writeFile } from 'node:fs/promises'
import { createServer } from 'vite'
import { chromium } from 'playwright'
import path from 'node:path'

const output = path.resolve(process.env.FINAL_PRODUCT_VISUAL_OUTPUT || '../.runtime/final-product-audit/visual')
await mkdir(output, {recursive:true})
process.env.VITE_API_BASE_URL = 'http://127.0.0.1:58291'
const fixture = spawn(process.execPath, ['tests/fixtures/final-ui-visual-fixture-backend.mjs'], {env:{...process.env, FINAL_UI_FIXTURE_PORT:'58291'}, stdio:'ignore', windowsHide:true})
const vite = await createServer({server:{host:'127.0.0.1',port:58272,strictPort:true},logLevel:'error'})
const contextQuery = '?farm=farm_visual_001&field=field_visual_001&season=season_visual_001'
const scenarios = [
  ['assistant','/assistant','.assistant-page'], ['farms','/farms','.farms-page'],
  ['field','/fields/field_visual_001','.field-page'], ['results','/results','.results-page__filter'],
  ['existing-result','/results/alg_result_rgb001','.result-detail-page__panel'],
  ['task-running','/tasks/alg_task_running001','.task-detail-overview'],
  ['task-failure','/tasks/alg_task_failed001','.task-detail-overview'],
  ['rgb','/expert/rgb'+contextQuery,'.product-workspace'],
  ['m3m-blocked','/expert/multispectral'+contextQuery,'.product-workspace'],
  ['cultivation','/expert/cultivation'+contextQuery,'.product-workspace'],
  ['satellite','/expert/satellite','[data-testid=satellite-workspace]'],
  ['phenology-blocked','/expert/phenology'+contextQuery,'.phenology-governed'],
  ['knowledge','/knowledge','.knowledge-page'],
  ['unauthorized','/admin','.access-denied','admin-unauthorized'],
  ['degraded','/knowledge','.knowledge-page','knowledge-degraded'],
  ['not-found','/no-such-product-route','main'],
  ['results-empty','/results','main'], ['results-error','/results','main'],
  ['login','/auth/login','.login-page'], ['session-expired','/results','.login-page__session-alert'],
  ['results-loading','/results','.results-page__loading'], ['knowledge-source','/knowledge','.knowledge-page'],
]
let browser
const evidence=[]
try {
  await vite.listen()
  for(let n=0;n<50;n++){try{if((await fetch('http://127.0.0.1:58291/__fixture/health')).ok)break}catch{}await new Promise(r=>setTimeout(r,100))}
  browser=await chromium.launch({headless:true})
  for(const width of [1920,1440,1024,768,390]) for(const [id,route,selector,state] of scenarios.filter(s=>!process.env.FINAL_PRODUCT_SCENARIOS || process.env.FINAL_PRODUCT_SCENARIOS.split(',').includes(s[0]))){
    const context=await browser.newContext({viewport:{width,height:width===390?844:1000},locale:'zh-CN',reducedMotion:'reduce',extraHTTPHeaders:state?{'x-rice-visual-state':state}:{}})
    const page=await context.newPage(); const errors=[];const mutations=[]
    page.on('pageerror',error=>errors.push(error.message))
    await page.route('**/api/**', async intercepted=>{
      const req=intercepted.request();const u=new URL(req.url())
      if(req.method()==='POST' && /\/submissions$|\/algorithms\/tasks$|\/create-task$/.test(u.pathname)) {mutations.push(u.pathname);return intercepted.abort()}
      if(id==='login'&&u.pathname==='/api/auth/context')return intercepted.fulfill({status:401,json:{detail:'TEST ONLY expired session'}})
      if(id==='results-loading'&&u.pathname==='/api/algorithms/tasks')return new Promise(()=>{})
      if(id==='session-expired'&&u.pathname==='/api/algorithms/tasks')return intercepted.fulfill({status:401,json:{detail:'TEST ONLY expired session'}})
      if(id==='results-empty'&&u.pathname==='/api/algorithms/tasks')return intercepted.fulfill({json:{items:[],total:0,limit:20,offset:0}})
      if(id==='results-error'&&u.pathname==='/api/algorithms/tasks')return intercepted.fulfill({status:503,json:{detail:'TEST ONLY unavailable'}})
      if(u.pathname.includes('/authority/'))return intercepted.fulfill({json:{status:'missing',active:null,history:[],can_confirm:false}})
      if(u.pathname.endsWith('/submission-qualification'))return intercepted.fulfill({json:{ready:false,reason_codes:['SOURCE_AUTHORITY_REQUIRED'],input_fingerprint:null,assets:[],scope:{},source_versions:{}}})
      return intercepted.continue()
    })
    let failure=null
    try{
      await page.goto('http://127.0.0.1:58272'+route,{waitUntil:id==='results-loading'?'domcontentloaded':'networkidle'})
      await page.locator(selector).first().waitFor({timeout:12000})
      if(id==='knowledge-source'){await page.locator('.knowledge-page__list button').first().click();await page.locator('.knowledge-page__reading').waitFor()}
      await page.evaluate(()=>document.fonts.ready)
      await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
    }catch(error){failure=error.message.slice(0,300)}
    const metrics=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth+1,scrollWidth:document.documentElement.scrollWidth,width:innerWidth,text:document.body.innerText.slice(0,220),font:getComputedStyle(document.body).fontFamily,styles:document.styleSheets.length}))
    const file=`${width}-${id}.png`;await page.screenshot({path:path.join(output,file),fullPage:true})
    evidence.push({id,width,route,state:state||id,file,...metrics,errors,mutations,failure})
    await context.close()
  }
}finally{
  if(browser)await browser.close();await vite.close();fixture.kill()
  await writeFile(path.join(output,'audit.json'),JSON.stringify({source:'real Vue routes + isolated TEST ONLY HTTP fixture; zero native runs',scenarios:evidence},null,2))
}
const failures=evidence.filter(x=>x.failure||x.overflow||x.errors.length||x.mutations.length||!x.styles)
console.log(JSON.stringify({scenarios:evidence.length,failures},null,2))
if(failures.length)process.exitCode=1
