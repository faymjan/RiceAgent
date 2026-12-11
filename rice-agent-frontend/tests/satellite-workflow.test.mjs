import test,{after} from 'node:test'
import assert from 'node:assert/strict'
import {createServer} from 'vite'
const vite=await createServer({logLevel:'silent',appType:'custom',server:{middlewareMode:true}})
after(()=>vite.close())
const {satelliteStatus,locksSatellite,isQualitative}=await vite.ssrLoadModule('/src/domain/satellite.ts')
const {mapTaskStatus}=await vite.ssrLoadModule('/src/adapters/taskStatus.ts')
test('sync pending and interruption cannot imply cancel, queue or completion',()=>{
 for(const state of ['SUBMITTING','WAITING_REMOTE','outcome_unconfirmed']){assert.equal(locksSatellite(state),true);assert.doesNotMatch(satelliteStatus(state),/取消|排队|完成/)}
 assert.equal(mapTaskStatus('WAITING_REMOTE').executionComplete,false)
 assert.equal(mapTaskStatus('OUTCOME_UNCONFIRMED').status,'needs_attention')
 assert.equal(locksSatellite('success'),false)
})
test('qualitative source flags suppress numerical prescription semantics',()=>{
 for(const summary of [{mode:'qualitative'},{qualitative_degradation:true},{semantic_type:'qualitative_zones'}])assert.equal(isQualitative(summary),true)
 assert.equal(isQualitative({mode:'quantitative'}),false)
})
