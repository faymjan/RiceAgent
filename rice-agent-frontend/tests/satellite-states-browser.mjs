import {createServer} from 'vite'
import {chromium} from 'playwright'
import {mkdir,writeFile,readFile} from 'node:fs/promises'
import assert from 'node:assert/strict'
const output=process.env.SATELLITE_VISUAL_OUTPUT;if(!output)throw Error('SATELLITE_VISUAL_OUTPUT required')
const root=process.env.SATELLITE_RUNTIME_ROOT
const actual=JSON.parse(await readFile(root+'/upload-final-result.json','utf8'))
process.env.VITE_API_BASE_URL='http://127.0.0.1:64949'
const vite=await createServer({server:{host:'127.0.0.1',port:58196,strictPort:true},logLevel:'error'});await vite.listen();await mkdir(output,{recursive:true})
const browser=await chromium.launch({headless:true});const evidence=[]
try{
for(const width of [1440,390])for(const state of ['candidates','no-scene','provider-failure','qualitative']){
 const ctx=await browser.newContext({viewport:{width,height:1000}});await ctx.request.post('http://127.0.0.1:64949/api/auth/login',{data:{identifier:'sat-test-owner',password:'CONTROLLED_TEST_LOGIN_ONLY_08'}})
 const page=await ctx.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message))
 await page.route('**/api/agent/algorithm-tools/satellite/scenes',route=>route.fulfill({status:state==='provider-failure'?502:200,contentType:'application/json',body:JSON.stringify(state==='provider-failure'?{detail:'SATELLITE_DATA_SOURCE_UNAVAILABLE'}:{candidate_scenes:state==='no-scene'?[]:[{id:'UI_TEST_ONLY_S2_SCENE_01',shoot_date:'2025-06-12',cloud_cover:8,provider:'element84-earth-search',quality_status:'NOT_EVALUATED_UNTIL_CLIP'},{id:'UI_TEST_ONLY_S2_SCENE_02',shoot_date:'2025-06-17',cloud_cover:11,provider:'element84-earth-search',quality_status:'NOT_EVALUATED_UNTIL_CLIP'}]})}))
 if(state==='qualitative'){
  const fixture=structuredClone(actual);fixture.result.summary={mode:'qualitative',qualitative_degradation:true,semantic_type:'qualitative_zones',unit:'zone_id',numeric_dose_available:false,machine_prescription_available:false,valid_area_mu:23.4,scene_id:'UI_TEST_ONLY_QUALITATIVE',quality_trace:{confidence:'low',degrade_trigger:'CLOUD_QUALITY',reasons:['合成 UI 验收：有效像元不足以支持定量处方']}};fixture.result.warnings_json=['合成 UI 验收数据，不是新增 native 运行证据'];fixture.result.result_summary_json=fixture.result.summary;fixture.result.result_files=[];fixture.result_files=[]
  await page.route('**/api/algorithms/tasks/*/result',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(fixture)}))
 }
 await page.goto('http://127.0.0.1:58196/expert/satellite'+(state==='qualitative'?'?task='+actual.task_id:''));await page.getByTestId('satellite-workspace').waitFor()
 if(state==='qualitative'){
  await page.getByText('分区可用于诊断，不提供数值处方',{exact:true}).waitFor();await page.locator('[data-overlay-state=ready]').waitFor()
  assert.equal(await page.getByText('平均产品施用量',{exact:true}).count(),0)
  assert.equal(await page.getByLabel('剂量控制',{exact:true}).count(),0)
  assert.equal(await page.locator('.sat-files a').count(),0)
 }else{
  await page.getByLabel('基地',{exact:true}).selectOption('sat-test-farm');await page.getByLabel('季节',{exact:true}).selectOption('sat-test-season');
  await page.getByText('AOI 坐标 / GeoJSON',{exact:false}).click();
  const request=JSON.parse(await readFile(root+'/upload-request.json','utf8'));
  await page.getByLabel('AOI GeoJSON',{exact:true}).fill(JSON.stringify(request.scope.geometry));await page.getByRole('button',{name:'应用边界',exact:true}).click();
  await page.getByLabel('开始日期',{exact:true}).fill('2025-06-01');await page.getByLabel('结束日期',{exact:true}).fill('2025-06-30');
  await page.getByRole('button',{name:'检索候选影像',exact:true}).click()
  await page.getByText(state==='candidates'?'2025-06-12':state==='no-scene'?'当前范围没有可用场景':'当前操作未完成',{exact:true}).waitFor()
  if(state==='candidates'){await page.locator('input[type=radio]').first().check();assert.equal(await page.locator('input[type=radio]:checked').count(),1)}
  if(width===1440){if(state==='provider-failure')await page.locator('.sat-error').scrollIntoViewIfNeeded();else await page.getByText(state==='candidates'?'2025-06-12':'当前范围没有可用场景',{exact:true}).scrollIntoViewIfNeeded()}
 }
 await page.evaluate(state=>{const tag=document.createElement('div');tag.textContent='UI 状态验收 / FIXTURE ONLY / '+state;tag.style.cssText='position:fixed;top:0;left:0;z-index:99999;background:#553d19;color:white;font:12px sans-serif;padding:6px';document.body.append(tag)},state)
 await page.evaluate(()=>window.scrollTo(0,0));
 await page.screenshot({path:`${output}/fixture-${state}-${width}.png`,fullPage:true});assert.deepEqual(errors,[])
 evidence.push({width,state,fixture_only:true,errors,overflow:await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1)});await ctx.close()
}
await writeFile(output+'/fixture-state-report.json',JSON.stringify(evidence,null,2))
}finally{await browser.close();await vite.close()}
