import assert from 'node:assert/strict'
import test, { after } from 'node:test'
import { createServer } from 'vite'
const vite = await createServer({ logLevel:'silent', appType:'custom', server:{middlewareMode:true} })
after(() => vite.close())
const {mapAuthorizedResultPresentation} = await vite.ssrLoadModule('/src/adapters/resultPresentation.ts')
const {mapArtifactForUser} = await vite.ssrLoadModule('/src/adapters/artifact.ts')
const task={task_id:'alg_task_authority1',algorithm_id:'multispectral_fertilization',algorithm_key:'multispectral_fertilization',status:'success',created_at:'2026-09-15',has_result:true}
const response={task_id:task.task_id,status:'success',result:{id:'alg_result_authority1',task_id:task.task_id,algorithm_id:task.algorithm_id,status:'success',warnings:[],input_snapshot:{mapping_authority:{source_ref:'approved source',source_version:'v1',version:'confirmation-1',confirmed_by:'manager',confirmer_role:'farm_admin',confirmed_at:'2026-09-15',roles:{R:2,G:1,RE:3,NIR:4}}}},result_files:[]}
test('result provenance retains the execution attestation and explicit role indices',()=>{
 const view=mapAuthorizedResultPresentation(task,response)
 assert.ok(view)
 assert.equal(view.dataSources.find(item=>item.label==='本次波段映射').detail,'R → 2；G → 1；RE → 3；NIR → 4')
 assert.equal(view.dataSources.find(item=>item.label==='来源版本 / 确认版本').detail,'v1 / confirmation-1')
})
test('missing authority is never presented as a confirmed source',()=>{
 const view=mapAuthorizedResultPresentation(task,{...response,result:{...response.result,input_snapshot:{}}})
 assert.equal(view.dataSources.length,1)
})
test('registered machine and analysis roles group by metadata and retain the proxy URL',()=>{
 const proxy='/api/algorithms/tasks/alg_task_authority1/result/files/file-1/download'
 const machine=mapArtifactForUser({file_id:'file-1',file_name:'output.tif',file_type:'machine_prescription_geotiff',artifact_role:'machine_execution',status:'available',proxy_download_url:proxy})
 assert.equal(machine.group,'recommended');assert.equal(machine.downloadUrl,proxy)
 assert.equal(mapArtifactForUser({file_type:'prescription_geotiff',artifact_role:'analysis_prescription'}).group,'gis')
 assert.equal(mapArtifactForUser({file_name:'machine.zip'}).group,'technical')
})
test('an unavailable registered artifact has no download action',()=>{
 assert.equal(mapArtifactForUser({file_id:'missing',status:'missing',proxy_download_url:null}).downloadable,false)
})
