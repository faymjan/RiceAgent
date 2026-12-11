/** Browser contract/visual audit. API snapshots are test-only; no model runs here. */
import assert from 'node:assert/strict'
import { readFile, mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const report = JSON.parse(await readFile(process.env.PHENOLOGY_RUNTIME_REPORT || '../.runtime/phenology-governed-04/report.json', 'utf8'))
const output = path.resolve(process.env.PHENOLOGY_VISUAL_OUTPUT || '../.runtime/phenology-workflow/visual')
await mkdir(output, {recursive:true})
const browser = await chromium.launch({headless:true})
const evidence=[]
try {
  for(const width of [1920,1440,1024,768,390]) {
    for(const state of ['direct-ready','transplant-dates-ready','missing-weather','executing','success']) {
      const context=await browser.newContext({viewport:{width,height:width===390?844:1000}, locale:'zh-CN'})
      const page=await context.newPage()
      const errors=[]; page.on('pageerror',error=>errors.push(error.message))
      let submits=0, exactReads=0
      await page.route('**/api/agent/workspace/context**', async route=>{
        const response=await route.fetch(); const body=await response.json()
        for(const season of body.seasons) Object.assign(season, {variety_name:null, cultivation_method:state==='transplant-dates-ready'?'机插':'直播', sowing_date:'2026-06-01', transplanting_date:state==='transplant-dates-ready'?'2026-06-05':null})
        await route.fulfill({json:body})
      })
      await page.route('**/api/agent/algorithm-tools/submission-qualification', async route=>{
        const q=structuredClone(report.runs.async.qualification)
        if(state==='missing-weather') {q.ready=false; q.reason_codes=['WEATHER_AUTHORITY_REQUIRED']; q.phenology.weather=null; q.phenology.controlled_ready=false}
        if(state==='transplant-dates-ready') {q.ready=false; q.reason_codes=['PHENOLOGY_APPLICABILITY_MISMATCH']; q.phenology.mode='transplant'; q.phenology.dates.transplanting_date='2026-06-05'; q.phenology.controlled_ready=false}
        await route.fulfill({json:q})
      })
      await page.route('**/api/agent/algorithm-tools/submissions', async route=>{
        const request=route.request().postDataJSON(); assert.equal(request.mode,'phenology_async'); assert.deepEqual(request.parameters,{})
        submits++; await route.fulfill({json:report.runs.async.submission})
      })
      await page.route('**/api/algorithms/tasks/*/envelope', async route=>{
        const terminal=structuredClone(report.runs.async.terminal)
        if(state==='executing') {terminal.status='running'; terminal.result_id=null}
        await route.fulfill({json:terminal})
      })
      await page.route('**/api/algorithms/tasks/*/result', async route=>{exactReads++; await route.fulfill({json:report.runs.async.exact_result})})
      await page.goto('http://127.0.0.1:58257/?route=/expert/phenology', {waitUntil:'networkidle'})
      await page.locator('.phenology-governed').waitFor()
      const selects=page.locator('.context-selector select')
      await selects.nth(0).selectOption('farm_visual_001')
      await selects.nth(1).selectOption('field_visual_001')
      await selects.nth(2).selectOption('season_visual_001')
      await page.getByRole('button',{name:'核验预测条件',exact:true}).click()
      await page.getByText('生产预测仍被阻断 · 参数来源与生产适用性待确认',{exact:true}).waitFor()
      const execute=page.getByRole('button',{name:'运行受控预测',exact:true})
      if(['missing-weather','transplant-dates-ready'].includes(state)) assert.equal(await execute.isDisabled(),true)
      else {await page.locator('.controlled-ready').waitFor(); assert.equal(await execute.isEnabled(),true)}
      assert.equal(await page.locator('.phenology-governed input').count(),0)
      assert.equal(await page.locator('.phenology-governed details[open]').count(),0)
      if(['success','executing'].includes(state)) {
        await execute.click()
        if(state==='success') {
          await page.locator('.prediction-timeline li').last().waitFor()
          assert.equal(await page.locator('.prediction-timeline li').count(),10)
          assert.equal(await page.locator('.prediction-timeline').innerText().then(v=>v.includes('直播不适用')),true)
          const before=submits; await page.getByRole('button',{name:'读取此成果',exact:true}).click(); assert.equal(submits,before)
          assert.ok(exactReads >= 1)
        } else await page.getByRole('status').filter({hasText:'正在计算预测日期'}).waitFor()
      }
      await page.evaluate(()=>document.fonts.ready)
      const overflow=await page.evaluate(()=>document.documentElement.scrollWidth > innerWidth)
      assert.equal(overflow,false,`${width}/${state} overflow`)
      assert.deepEqual(errors,[])
      const file=`${width}-${state}.png`
      await page.evaluate(()=>window.scrollTo(0,0))
      await page.screenshot({path:path.join(output,file),fullPage:true})
      evidence.push({width,state,file,overflow,errors,submits,exactReads,
        transplant_boundary:state==='transplant-dates-ready'?'DATES_READY_PARAMETER_APPLICABILITY_BLOCKED':undefined})
      await context.close()
    }
  }
  await writeFile(path.join(output,'audit.json'),JSON.stringify({status:'PASS',scenarios:evidence},null,2))
  console.log(`PASS: ${evidence.length} real Vue responsive/state scenarios`)
} finally {await browser.close()}
