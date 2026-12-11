import test, {after} from 'node:test'
import assert from 'node:assert/strict'
import {createServer} from 'vite'
const vite=await createServer({logLevel:'silent',appType:'custom',server:{middlewareMode:true}})
after(()=>vite.close())
const {mapAuthorizedResultPresentation}=await vite.ssrLoadModule('/src/adapters/resultPresentation.ts')
const task={task_id:'prediction-task',algorithm_id:'phenology',algorithm_key:'phenology',status:'success',has_result:true,lifecycle_events:[]}
function mapped(summary) {
  return mapAuthorizedResultPresentation(task,{task_id:task.task_id,algorithm_id:'phenology',status:'success',
    result:{id:'alg_result_prediction',task_id:task.task_id,algorithm_id:'phenology',algorithm_key:'phenology',status:'success',
      result_summary_json:summary, warnings_json:['参数来源待确认'], numeric_result_allowed:false},result_files:[]})
}
test('predictions preserve ten stage slots in canonical order including null transplant',()=>{
  const keys=['sowing','emergence','transplanting','tillering','jointing','booting','heading','flowering','filling','maturity']
  const dates=Object.fromEntries([...keys].reverse().map(k=>[k,k==='transplanting'?null:'2026-06-01']))
  const result=mapped({phenology_dates:dates})
  assert.deepEqual(result.phenology.timeline.map(s=>s.label),['播种','出苗','移栽','分蘖','拔节','孕穗','抽穗','开花','灌浆','成熟'])
  assert.equal(result.phenology.timeline[2].value,'无移栽日期')
  assert.ok(result.warnings.includes('参数来源待确认'))
})
test('missing dates remain empty and model states do not become observations',()=>{
  const result=mapped({current_stage:'COMPUTING'})
  assert.deepEqual(result.phenology.timeline,[])
  assert.equal(result.phenology.currentStage,'')
})
