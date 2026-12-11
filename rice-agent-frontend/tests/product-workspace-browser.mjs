// TEST ONLY: existing real Vue routes, original HTTP fixture and isolated API overrides.
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { createServer } from 'vite'
import { chromium } from 'playwright'

const output=process.env.PRODUCT_UI_OUTPUT || 'E:/A-PL/_handoff/RICE_AGENT_IMPLEMENTATION_02_20260914/visual'
const polish=process.env.PRODUCT_UI_PROFILE==='polish'
const polishShots={1440:['cultivation-scope','cultivation-missing-binding','cultivation-inputs','cultivation-preflight-blocked','cultivation-partial-fixture','rgb-ready','m3m-blocked','satellite-blocked','phenology-blocked','cancel-requested','cancel-confirmed','assistant-choice','assistant-reuse','assistant-choice-selected'],390:['cultivation-scope','cultivation-missing-binding','cultivation-source-drawer','cultivation-inputs','cultivation-preflight-blocked','cultivation-partial-fixture','rgb-ready','m3m-blocked','satellite-blocked','phenology-blocked','assistant-choice','assistant-reuse','rgb-parameters','rgb-input-asset'],1920:['cultivation-scope','rgb-ready'],1024:['cultivation-inputs','rgb-ready','m3m-blocked'],768:['cultivation-preflight-blocked','satellite-blocked']}
const widths=(process.env.PRODUCT_UI_WIDTHS || '1920,1440,1024,768,390').split(',').map(Number)
await mkdir(output,{recursive:true})
process.env.VITE_API_BASE_URL='http://127.0.0.1:58291'
const fixture=spawn(process.execPath,['tests/fixtures/final-ui-visual-fixture-backend.mjs'],{env:{...process.env,FINAL_UI_FIXTURE_PORT:'58291'},stdio:'pipe',windowsHide:true})
const vite=await createServer({server:{host:'127.0.0.1',port:58272,strictPort:true},logLevel:'error'})
let browser
const reports=[]
const farm='farm_visual_001',season='season_visual_001',fields=['field_visual_001','field_visual_002']
const input={target_yield_kg_per_mu:650,seed_purity_percent:98,germination_rate_percent:92,emergence_rate_percent:88,thousand_grain_weight_g:27.5,optimal_density_plants_m2:280}
const soil={ph:6.4,organic_matter_g_kg:28.4,total_n_g_kg:1.65,alkali_hydrolyzable_n_mg_kg:116,available_p_mg_kg:19.2,available_k_mg_kg:96}
const candidate=id=>({sampling_point_id:'sample-'+id,sample_code:id===fields[0]?'E01-2026-08':'N02-2026-08',sampled_at:'2026-08-12',source_file:'合成验收土样记录.xlsx',confidence_level:'high',need_manual_review:false,status:'VALID',blocker_codes:[],values:soil})
async function prepare(page,kind){
  let bound=false; const requests=[]; const errors=[]
  page.on('pageerror',e=>{errors.push(e.message);console.log('PAGE ERROR',e.message)})
  page.on('console',m=>{if(m.type()==='error'){errors.push(m.text());console.log('BROWSER',m.text())}})
  await page.route('**/*', async route=>{
    const u=new URL(route.request().url())
    if(process.env.PRODUCT_UI_DEBUG) console.log('REQUEST',u.href)
    if(u.hostname!=='127.0.0.1'||!['58272','58291'].includes(u.port))return route.abort()
    if(u.port!=='58291')return route.continue()
    const body=route.request().postDataJSON?.() || {}
    const respond=value=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(value),headers:{'access-control-allow-origin':'http://127.0.0.1:58272','access-control-allow-credentials':'true'}})
    if(route.request().method()==='OPTIONS')return respond({})
    requests.push({path:u.pathname,method:route.request().method(),body})
    if(u.pathname==='/api/agent/workspace/context'){const r=await route.fetch();const data=await r.json();for(const f of data.farms||[])f.farm_name='合成验收农场';if(data.current_farm)data.current_farm.farm_name='合成验收农场';return respond(data)}
    if(u.pathname==='/api/auth/context'){
      const r=await route.fetch(); const data=await r.json(); data.display_name='验收测试用户'; data.scope_summary.org_scope='合成测试数据 · 非生产';return respond(data)
    }
    if(u.pathname.includes('/authority/') || u.pathname.includes('/weather-authority/'))return respond({ready:false,current:null,history:[],can_confirm:false,expected_version:null,latitude:null,longitude:null,reason_codes:['SOURCE_AUTHORITY_REQUIRED'],original_value:'直播'})
    if(u.pathname.endsWith('/cultivation/sampling-options')){
      const id=u.searchParams.get('field_id'); return respond({farm_id:farm,season_id:season,field_id:id,current_binding_id:bound?'binding-'+id:null,current_sampling_point_id:bound?'sample-'+id:null,candidates:[candidate(id)]})
    }
    if(u.pathname.includes('/cultivation/sampling-bindings/')){bound=true;const id=u.pathname.split('/').pop();return respond({binding_id:'binding-'+id,farm_id:farm,season_id:season,field_id:id,effective_sampling_point_id:body.effective_sampling_point_id,status:'BOUND_VALID',updated_at:'2026-09-15T00:00:00Z'})}
    if(u.pathname.endsWith('/recommend')&&body.cultivation_inputs){
      const rows=(body.selected_fields||[]).map(f=>({field_id:f.field_id,field_name:f.field_id===fields[0]?'东区一号田':'北片试验田',effective_sampling_point_id:bound?'sample-'+f.field_id:null,status:bound?'BOUND_VALID':'MISSING',eligible:bound,blocker_codes:bound?[]:['SAMPLING_BINDING_MISSING'],blocker_message:bound?'':'缺少采样绑定',sample_values:bound?soil:null}))
      return respond({status:'blocked',capability:'cultivation_plan_generation',recommended_algorithm_key:'cultivation',display_name:'栽培方案',reason:'合成验收：检查独立田块数据',can_create_task:false,blocked_actions:[],limitations:[],next_actions:[],cultivation_preflight:{selected_count:rows.length,ready_count:bound?rows.length:0,blocked_count:bound?0:rows.length,blocked_fields:bound?[]:rows.map(r=>r.field_id),can_submit:bound,fields:rows}})
    }
    if(u.pathname.endsWith('/submission-qualification')){
      const reasons=body.tool==='cultivation'?['PLANTING_SYSTEM_MAPPING_UNRESOLVED']:body.mode==='m3m_multiband'?['BAND_MAPPING_AUTHORITY_REQUIRED']:kind==='rgb-blocked'?['RGB_ORTHOMOSAIC_PROVENANCE_REQUIRED']:[]
      return respond({ready:reasons.length===0,reason_codes:reasons,input_fingerprint:reasons.length?null:'TEST-ONLY-FINGERPRINT-'+body.parameters.Ns,assets:body.assets?.map(a=>({...a,version:'TEST-ONLY-SHA256-20260818',source:'登记无人机影像 · 合成验收',crs:'EPSG:4326',capture_date:'2026-08-18'}))||[],scope:{farm_id:farm,field_id:fields[0],season_id:season},source_versions:{fixture:'TEST ONLY'}})
    }
    if(u.pathname.endsWith('/cancel'))return respond({status:'running',raw_response:{cancel_requested:true}})
    if(u.pathname.endsWith('/submissions')&&kind==='rgb-cancel')return respond({request_id:body.request_id,status:'accepted',submitted:true,reason_codes:[],task_id:'alg_task_running001',result_id:null,external_task_id:'TEST-ONLY-native',lifecycle:{available_actions:['read_status','request_cancel']}})
    if(u.pathname.endsWith('/submissions'))return respond({request_id:body.request_id,status:'outcome_unconfirmed',submitted:false,reason_codes:['RECONCILIATION_REQUIRED'],task_id:null,result_id:null,external_task_id:null,lifecycle:{available_actions:[]}})
    if(u.pathname.includes('/cultivation/batches/'))return respond({batch_id:'alg_task_fixture_batch',parent_task_id:'alg_task_fixture_batch',farm_id:farm,season_id:season,status:'partial_success',selected_count:2,ready_count:2,blocked_count:0,can_submit:false,child_tasks:[{field_id:fields[0],effective_sampling_point_id:'sample-a',registry_task_id:'alg_task_cultivation001',result_id:'alg_result_cultivation001',status:'success'},{field_id:fields[1],effective_sampling_point_id:'sample-b',registry_task_id:'alg_task_failed001',status:'failed',error_message:'TEST ONLY partial failure'}]})
    if(u.pathname==='/api/algorithms/tasks/alg_task_running001'&&kind.startsWith('cancel-')){const r=await route.fetch();const data=await r.json();data.status=kind==='cancel-confirmed'?'cancelled':'running';data.raw_response={cancel_requested:true};data.message='TEST ONLY cancellation fixture';if(kind==='cancel-confirmed'){data.lifecycle_history_status='COMPLETE';data.lifecycle_events.push({event_id:'fixture-cancel-confirmed',task_id:data.task_id,status:'CANCELLED',occurred_at:'2026-09-15T08:00:00+08:00',source:'visual_fixture'});data.finished_at='2026-09-15T08:00:00+08:00'}return respond(data)}
    return route.continue()
  })
  return {requests,errors}
}
async function shot(page,id,evidence){
  await page.evaluate(()=>document.fonts.ready)
  await page.evaluate(()=>{if(document.activeElement instanceof HTMLElement)document.activeElement.blur();window.scrollTo(0,0)})
  await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))))
  await page.evaluate(()=>window.scrollTo({top:0,behavior:'instant'}))
  await page.evaluate(()=>new Promise(r=>requestAnimationFrame(r)))
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1)
  assert.equal(overflow,false,id+' horizontal overflow');assert.deepEqual(evidence.errors,[],id+' browser errors')
  if(polish && !polishShots[page.viewportSize().width]?.includes(id.replace(/-\d+$/,'')))return
  const mobileSubmit=page.viewportSize().width===390 && /^(rgb-ready|m3m-blocked)-/.test(id)
  if(mobileSubmit){const submit=page.getByRole('button',{name:'提交分析',exact:true});await submit.scrollIntoViewIfNeeded();await page.evaluate(()=>window.scrollTo(0,document.documentElement.scrollHeight));const box=await submit.boundingBox();const nav=await page.locator('.global-sidebar').boundingBox();assert.ok(box.y+box.height<nav.y,id+' submit above navigation')}
  if(id.startsWith('assistant')){await page.locator('.conversation-thread').evaluate(e=>e.scrollTo({top:e.scrollHeight,behavior:'instant'}));await page.getByRole('button',{name:'回到最新',exact:true}).waitFor({state:'hidden'})}
  const file=path.join(output,id+'.png');await page.screenshot({path:file,fullPage:!id.includes('source-drawer') && !mobileSubmit && !(id.startsWith('assistant') && page.viewportSize().width===390)})
  assert.equal(overflow,false,id+' horizontal overflow');assert.deepEqual(evidence.errors,[],id+' browser errors')
  const reducedMotion=await page.evaluate(()=>({enabled:matchMedia('(prefers-reduced-motion: reduce)').matches,transitions:[...document.querySelectorAll('.product-workspace button')].every(e=>getComputedStyle(e).transitionDuration==='0s')}))
  assert.equal(reducedMotion.enabled,true);assert.equal(reducedMotion.transitions,true,id+' reduced motion')
  reports.push({reducedMotion,id,file,width:page.viewportSize().width,overflow,errors:evidence.errors,requests:evidence.requests})
}
try{
  await vite.listen()
  for(let n=0;n<50;n++){try{if((await fetch('http://127.0.0.1:58291/__fixture/health')).ok)break}catch{}await new Promise(r=>setTimeout(r,100))}
  const {mapAssistantExecution}=await vite.ssrLoadModule('/src/adapters/assistantExecution.ts')
  browser=await chromium.launch({headless:true})
  for(const width of widths){
    const context=await browser.newContext({viewport:{width,height:width===390?844:1000},locale:'zh-CN',reducedMotion:'reduce'})
    const page=await context.newPage();const evidence=await prepare(page,'cultivation')
    await page.goto(`http://127.0.0.1:58272/expert/cultivation?farm=${farm}&field=${fields[0]}&season=${season}`)
    await page.locator('.pw-stage-nav').waitFor();await page.getByRole('button',{name:'移出本次',exact:true}).first().waitFor()
    assert.equal(await page.locator('.product-workspace > section').count(),1)
    await shot(page,`cultivation-scope-${width}`,evidence)
    const selectedBefore=await page.locator('.pw-context').innerText()
    assert.equal(await page.getByRole('link',{name:'查看田块',exact:true}).count(),3)
    await page.getByRole('link',{name:'查看田块',exact:true}).nth(1).click()
    await page.waitForURL('**/fields/'+fields[1]);await page.goBack();await page.getByRole('button',{name:'移出本次',exact:true}).waitFor()
    assert.equal(await page.locator('.pw-context').innerText(),selectedBefore,'browse preserves scope')
    await page.getByRole('button',{name:'移出本次',exact:true}).click()
    assert.ok((await page.locator('.pw-context').innerText()).includes('0 个田块'))
    await page.getByRole('button',{name:'加入本次',exact:true}).first().click()
    await page.getByLabel('生产季',{exact:true}).selectOption(season)
    await page.locator('.pw-stage-nav button').nth(1).click()
    await page.getByText('这块田尚未绑定采样数据').waitFor();await shot(page,`cultivation-missing-binding-${width}`,evidence)
    if(width===390){await page.getByRole('button',{name:'采样来源与绑定',exact:true}).click();await page.getByRole('button',{name:'绑定采样数据',exact:true}).waitFor();const drawer=await page.locator('.pw-source-drawer').boundingBox();const nav=await page.locator('.global-sidebar').boundingBox();assert.ok(drawer.y+drawer.height<nav.y,'drawer above navigation');await shot(page,`cultivation-source-drawer-${width}`,evidence);await page.getByRole('button',{name:'关闭采样来源',exact:true}).click()}
    await page.locator('.pw-stage-nav button').nth(2).click()
    for(const [label,value] of [['目标产量',650],['目标密度',280],['种子纯度',98],['发芽率',92],['出苗率',88],['千粒重',27.5]])await page.getByLabel(label,{exact:false}).fill(String(value))
    if(width===390){const field=page.getByLabel('千粒重',{exact:false});await field.focus();await page.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));const box=await field.boundingBox();assert.ok(box.y+box.height<844-65,'focused input above bottom navigation')}
    if(width===390){
      const last=page.getByRole('button',{name:'下一步 · 整批预检',exact:true});await last.scrollIntoViewIfNeeded()
      await page.evaluate(()=>window.scrollTo(0,document.documentElement.scrollHeight));const box=await last.boundingBox()
      const nav=await page.locator('.global-sidebar').boundingBox();assert.ok(box.y+box.height<=nav.y,'last action above bottom nav')
    }
    await page.locator('.pw-panel-heading').scrollIntoViewIfNeeded();await shot(page,`cultivation-inputs-${width}`,evidence)
    await page.locator('.pw-stage-nav button').nth(3).click();await page.getByRole('button',{name:'检查全部田块',exact:true}).click()
    await page.getByText('整批提交已阻断',{exact:true}).waitFor();assert.equal(await page.getByRole('button',{name:'提交并生成方案'}).isDisabled(),true)
    assert.ok(!evidence.requests.some(r=>r.path.endsWith('/submissions')||r.path.endsWith('/create-task')))
    await shot(page,`cultivation-preflight-blocked-${width}`,evidence)
    await page.getByRole('button',{name:'查看并修正',exact:true}).first().click();assert.ok(await page.getByText('这块田尚未绑定采样数据').isVisible())
    await page.reload();await page.locator('.pw-stage-nav').waitFor();await page.locator('.pw-stage-nav button').nth(2).click();await page.getByLabel('目标产量',{exact:false}).waitFor();assert.equal(await page.getByLabel('目标产量',{exact:false}).inputValue(),'650','draft restored')
    await page.locator('.pw-stage-nav button').nth(1).click()
    if(width===390)await page.getByRole('button',{name:'采样来源与绑定',exact:true}).click()
    await page.getByLabel('有效采样记录',{exact:true}).selectOption('sample-'+fields[0])
    await page.getByRole('button',{name:'绑定采样数据',exact:true}).click()
    await page.getByText('绑定已齐 · 待预检',{exact:true}).waitFor()
    assert.equal(await page.locator('.pw-metrics dd').first().innerText(),'6.4\npH')
    if(width===390)await page.getByRole('button',{name:'关闭采样来源',exact:true}).click()
    await shot(page,`cultivation-bound-source-${width}`,evidence)
    await page.goto(`http://127.0.0.1:58272/expert/cultivation?farm=${farm}&field=${fields[0]}&season=${season}&batch=alg_task_fixture_batch`)
    await page.getByText('部分田块完成，请查看独立结果').waitFor();await shot(page,`cultivation-partial-fixture-${width}`,evidence)
    await context.close()
    for(const kind of ['rgb-ready','rgb-cancel','rgb-blocked','m3m-blocked','satellite-blocked','phenology-blocked','cancel-requested','cancel-confirmed','assistant-choice','assistant-reuse'].filter(kind => !process.env.PRODUCT_UI_EXCLUDE?.split(',').includes(kind))){
      const context=await browser.newContext({viewport:{width,height:width===390?844:1000},locale:'zh-CN',reducedMotion:'reduce'})
      const page=await context.newPage();const evidence=await prepare(page,kind)
      if(kind.startsWith('assistant')){
        const reuse=kind.endsWith('reuse')
        const raw={task_type:'RGB_FERTILIZATION',selected_algorithms:reuse?['rgb_fertilization']:[],eligibility:[],execution_status:reuse?'existing_result_read':'needs_user_choice',execution_steps:[],task_ids:reuse?['alg_task_rgb001']:[],result_ids:reuse?['alg_result_rgb001']:[],warnings:[],blocked_reasons:[],answer:'',orchestration_decision:{decision_type:reuse?'REUSE_EXISTING_RESULT':'NEEDS_USER_CHOICE',human_explanation:reuse?'已找到输入一致的原处方，本次没有创建新任务。':'请选择本次使用的数据来源，各空间处方保持独立。',submitted:false,decision_basis:[],candidate_tools:[{tool_key:'rgb_fertilization',user_label:'RGB 追肥',data_source_label:'RGB 正射影像 · 地块范围',eligible:true},{tool_key:'multispectral_fertilization',user_label:'多光谱追肥',data_source_label:'多光谱影像 · 波段来源需核对',eligible:true}]}}
        const presentation=mapAssistantExecution(raw)
        await page.addInitScript(p=>{localStorage.setItem('rice_agent_chat_sessions_v2:visual_fixture_user:visual_fixture_org',JSON.stringify([{id:'product-visual',title:'合成验收 · 决策行为',createdAt:'2026-09-15T00:00:00Z',updatedAt:'2026-09-15T00:00:00Z',messages:[{id:'u',role:'user',content:'核对本次处方分析方式。',createdAt:'08:00'},{id:'a',role:'assistant',content:'合成数据验收：本次决策如下。',createdAt:'08:01',generationStatus:'done',assistantExecution:p}]}]))},presentation)
        await page.goto('http://127.0.0.1:58272/assistant/c/product-visual');await page.locator('.execution-card').waitFor();await page.locator('.execution-card').scrollIntoViewIfNeeded();const latest=page.getByRole('button',{name:'回到最新',exact:true});if(await latest.isVisible()){await latest.click();await page.waitForFunction(()=>{const e=document.querySelector('.conversation-thread');return e.scrollHeight-e.scrollTop-e.clientHeight<36})}
      }else if(kind.startsWith('satellite')||kind.startsWith('phenology')){
        await page.goto(`http://127.0.0.1:58272/expert/${kind.split('-')[0]}`)
        await page.getByText('正式派发未开放',{exact:true}).waitFor()
        assert.equal(await page.getByRole('button',{name:'提交分析',exact:true}).count(),0)
      }else if(kind.startsWith('cancel')){
        await page.goto('http://127.0.0.1:58272/tasks/alg_task_running001');await page.locator('.task-detail-overview').waitFor();assert.ok((await page.locator('body').innerText()).includes(kind==='cancel-confirmed'?'已取消':'取消已请求'))
      }else{
        const m3m=kind.startsWith('m3m');await page.goto(`http://127.0.0.1:58272/expert/${m3m?'multispectral':'rgb'}?farm=${farm}&field=${fields[0]}&season=${season}`)
        await page.getByLabel('影像资产',{exact:true}).selectOption(m3m?'asset_visual_m3m001':'asset_visual_rgb001')
        if(width===390){
          if(kind==='rgb-ready')await shot(page,`rgb-input-asset-${width}`,evidence)
          await page.getByRole('button',{name:'下一步 · 业务参数',exact:true}).click()
          assert.equal(await page.locator('.pw-spatial-pane.is-active').count(),1,'one mobile section expanded')
        }
        for(const [label,value] of [['含氮量 N%',46],['基准氮量 Ns · kg N/ha',100],['施肥时点 DAT · 天',30],['分级数',3],...(!m3m?[['PNC 缩放系数',10]]:[])])await page.getByLabel(label,{exact:true}).fill(String(value))
        await page.getByLabel('水稻类型',{exact:true}).selectOption('japonica')
        if(width===390){
          if(kind==='rgb-ready')await shot(page,`rgb-parameters-${width}`,evidence)
          await page.getByRole('button',{name:'下一步 · 核验与提交',exact:true}).click()
        }
        await page.getByRole('button',{name:'检查分析条件',exact:true}).click();await page.waitForFunction(()=>!document.querySelector('.eligibility-rail')?.textContent?.includes('正在核验…'))
        if(['rgb-ready','rgb-cancel'].includes(kind)){await page.getByRole('heading',{name:'输入核验通过',exact:true}).waitFor();await page.getByText('已核对本次参数与数据来源').click();assert.equal(await page.getByRole('button',{name:'提交分析',exact:true}).isDisabled(),false)}else assert.equal(await page.getByRole('button',{name:'提交分析',exact:true}).isDisabled(),true)
        await page.locator('.spatial-safe-workspace').scrollIntoViewIfNeeded()
      }
      if(kind==='rgb-cancel'){
        await page.getByRole('button',{name:'提交分析',exact:true}).click()
        await page.getByRole('button',{name:'请求取消任务',exact:true}).click()
        await page.getByRole('heading',{name:'取消已请求',exact:true}).waitFor()
        assert.equal(await page.getByRole('button',{name:'请求取消任务',exact:true}).count(),0)
      }
      await shot(page,`${kind}-${width}`,evidence)
      if(kind==='assistant-choice'){
        const proceed=page.getByRole('button',{name:'继续',exact:true});assert.equal(await proceed.isDisabled(),true)
        await page.getByRole('radio').first().click();assert.equal(await proceed.isDisabled(),false)
        await shot(page,`assistant-choice-selected-${width}`,evidence)
      }
      if(kind==='rgb-ready'){
        if(width===390)await page.locator('#spatial-stage-2 > .pw-mobile-section-head').click()
        await page.getByLabel('基准氮量 Ns · kg N/ha',{exact:true}).fill('110')
        if(width===390){await page.getByRole('button',{name:'下一步 · 核验与提交',exact:true}).click();await page.locator('#spatial-stage-2 > .pw-mobile-section-head').click();assert.equal(await page.getByLabel('基准氮量 Ns · kg N/ha',{exact:true}).inputValue(),'110','section changes preserve draft');await page.getByRole('button',{name:'下一步 · 核验与提交',exact:true}).click()}
        assert.equal(await page.getByRole('button',{name:'提交分析',exact:true}).isDisabled(),true)
        await page.getByText('输入已改变，旧资格已失效。请重新检查。',{exact:true}).waitFor()
        await page.getByRole('button',{name:'检查分析条件',exact:true}).click()
        await page.getByText('已核对本次参数与数据来源').click()
        await page.getByRole('button',{name:'提交分析',exact:true}).click()
        await page.getByRole('button',{name:'核对原提交',exact:true}).waitFor()
        const original=evidence.requests.find(r=>r.path.endsWith('/submissions')).body
        // Simulate reload in the persisted-before-response crash window.
        await page.evaluate(()=>{const key=Object.keys(localStorage).find(k=>k.startsWith('rice-spatial-draft-v1:'));const v=JSON.parse(localStorage.getItem(key));v.outcome=null;localStorage.setItem(key,JSON.stringify(v))})
        await page.reload();await page.getByRole('button',{name:'核对原提交',exact:true}).waitFor()
        assert.equal(await page.getByLabel('基准氮量 Ns · kg N/ha',{exact:true}).isDisabled(),true)
        await page.getByRole('button',{name:'核对原提交',exact:true}).click()
        await page.waitForFunction(()=>!document.querySelector('.eligibility-rail button')?.disabled)
        const posts=evidence.requests.filter(r=>r.path.endsWith('/submissions'))
        assert.equal(posts.length,2);assert.deepEqual(posts[1].body,original,'unknown replay preserves exact identity')
        await shot(page,`rgb-outcome-unconfirmed-${width}`,evidence)
      }

      await context.close()
    }
    console.log(`PASS real Vue browser scenarios at ${width}px`)
  }
}catch(error){for(const context of browser?.contexts()||[])for(const page of context.pages()){await page.screenshot({path:path.join(output,'failure.png'),fullPage:true});console.log('FAILURE PAGE',page.url(),await page.content())}throw error}finally{await browser?.close();await vite.close();fixture.kill();await writeFile(path.join(output,'BROWSER_EVIDENCE.json'),JSON.stringify(reports,null,2))}
console.log(`PASS ${reports.length} screenshots; no real algorithm or production DB`)
