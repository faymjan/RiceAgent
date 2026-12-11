<template>
  <div @focusin="revealWorkspaceControl" class="product-workspace spatial-safe-workspace" :data-mode="mode">
    <div class="pw-context"><div class="pw-context-object"><small>{{ blockedTool ? '当前能力' : '当前输入模式' }}</small><strong>{{ blockedTool ? '来源准备' : isM3m ? '单多波段影像' : '单 RGB 正射' }}</strong></div><span class="pw-context-state"><small>{{ blockedTool ? '正式派发未开放' : '草稿随输入保存在本机' }}</small></span></div>
    <section v-if="blockedTool" class="pw-panel pw-readiness-workspace">
      <header class="pw-panel-heading"><div><span class="pw-eyebrow">READINESS / 来源就绪条件</span><h2>正式执行前，还需要这些来源</h2><p>已登记的历史任务和结果仍可查看。当前不能创建新的正式分析。</p></div><span class="pw-tag pw-tag--blocked">尚未开放</span></header>
      <div class="pw-grid pw-readiness-layout"><div class="pw-body"><div class="pw-section-caption"><h3>待核验的依赖</h3><span>来源齐备后再核对执行资格</span></div><ol class="pw-dependencies"><li v-for="(item,index) in sourceRequirements" :key="item"><span class="pw-dependency-node">{{ index + 1 }}</span><div><div class="pw-dependency-title"><h3>{{ item }}</h3><span class="pw-tag pw-tag--blocked">待确认</span></div><p>需要有权维护者提供并完成来源核验</p><small>解锁条件 · 可核验的授权来源与版本</small></div></li></ol></div>
        <aside class="pw-inset pw-readiness-actions"><span class="pw-eyebrow">当前仍可做</span><h3>继续处理已有信息</h3><p>来源准备不会影响已有成果的查看。</p><RouterLink class="pw-primary" to="/results">查看已有成果</RouterLink><RouterLink class="pw-secondary" to="/assistant">返回智能助手</RouterLink><details class="pw-provenance"><summary>查看能力说明</summary><p>{{ toolKey === 'satellite' ? '卫星正式同步模式暂未接入，不提供取消入口。定性分区不表示施肥用量。' : '生育期结果属于模型预测，不能作为当前已观测阶段。' }}</p></details></aside>
      </div>
    </section>
    <template v-else>
      <div class="pw-mode" role="tablist" aria-label="输入模式"><button role="tab" type="button" aria-selected="true" aria-checked="true">{{ isM3m ? '单多波段' : '单 RGB 正射' }}</button><button role="tab" type="button" disabled aria-selected="false">{{ isM3m ? '分波段 · 尚未接入' : '三文件 · 尚未接入' }}</button></div>
      <div class="pw-grid pw-spatial-layout"><div class="pw-stack">
        <section id="spatial-stage-1" class="pw-panel pw-spatial-pane pw-input-surface" :class="{ 'is-active': mobileStep === 1 }">
          <button class="pw-mobile-section-head" type="button" :aria-expanded="mobileStep === 1" @click="showSection(1)"><b>01</b><span>输入资产<small>{{ selected?.asset_name || '选择已授权影像' }}</small></span><em>{{ mobileStep === 1 ? '当前' : '编辑' }}</em></button>
          <div class="pw-section-content"><header class="pw-panel-heading"><div><span class="pw-eyebrow">01 / 输入资产</span><h2>{{ isM3m ? '选择影像并核对波段来源' : '选择已登记的正射影像' }}</h2><p>选择授权影像后，核对来源与空间信息。</p></div></header>
          <div class="pw-body pw-stack"><label class="pw-control"><span>影像资产</span><select aria-label="影像资产" v-model="assetId" :disabled="locked"><option value="">选择影像资产</option><option v-for="asset in assets" :key="asset.asset_id" :value="asset.asset_id">{{ asset.asset_name }}</option></select></label>
            <p v-if="!assets.length" class="pw-notice">当前授权范围内暂无适用影像，请先登记对应类型的资产。</p>
            <div v-if="selected" class="pw-input-provenance"><div class="pw-section-caption"><h3>资产与来源</h3><span>登记信息 / 服务端核验</span></div><dl v-if="selected" class="pw-facts asset-facts"><div><dt>资产身份</dt><dd>{{ selected.asset_id }}</dd></div><div><dt>采集日期</dt><dd>{{ selected.capture_date || '未登记' }}</dd></div><div><dt>来源</dt><dd>{{ fact('source', selected.sensor_type) }}</dd></div><div><dt>资产版本</dt><dd>{{ fact('version') }}</dd></div><div><dt>空间参考</dt><dd>{{ fact('crs') }}</dd></div><div><dt>边界</dt><dd>{{ !qualification ? '等待服务端核验边界来源' : qualification.reason_codes.includes('REGISTERED_BOUNDARY_AUTHORITY_REQUIRED') ? '附带边界待核对' : '未选择裁剪边界 · 使用影像范围' }}</dd></div></dl></div>
            <div v-if="isM3m" id="mapping-source"><SourceAuthorityControl v-if="assetId" kind="m3m" :resource-id="assetId" :locked="locked" @changed="authorityChanged" /><p v-else class="pw-notice">选择影像后核对 R / G / RE / NIR 波段来源。</p></div>
          </div><footer class="pw-actions pw-mobile-actions"><button class="pw-primary" type="button" @click="showSection(2)">下一步 · 业务参数</button></footer></div>
        </section>
        <section id="spatial-stage-2" class="pw-panel pw-spatial-pane" :class="{ 'is-active': mobileStep === 2 }">
          <button class="pw-mobile-section-head" type="button" :aria-expanded="mobileStep === 2" @click="showSection(2)"><b>02</b><span>业务参数<small>{{ parameterSummary }}</small></span><em>{{ mobileStep === 2 ? '当前' : '编辑' }}</em></button>
          <div class="pw-section-content"><header class="pw-panel-heading"><div><span class="pw-eyebrow">02 / 业务参数</span><h2>核对肥料与施用条件</h2><p>使用本次明确填写的数值，参数来源随请求保存。</p></div></header><div class="pw-body pw-stack">
            <div class="pw-input-group pw-stack"><div class="pw-section-caption"><h3>肥料与基准</h3><span>按实际业务来源填写</span></div><div class="pw-fields"><label class="pw-control"><span>肥料产品</span><select disabled><option>自定义含氮肥料 · 按含氮量计算</option></select><small>请按实际肥料产品标签填写 N%。</small></label><label class="pw-control"><span>含氮量 N%</span><input v-model.number="params.nitrogen_percent" :disabled="locked" type="number" min="0.01" max="100" placeholder="产品标示的含氮百分比" /></label><label class="pw-control"><span>基准氮量 Ns · kg N/ha</span><input v-model.number="params.Ns" :disabled="locked" type="number" min="0" max="1000" placeholder="填写本次基准氮量" /></label><label class="pw-control"><span>施肥时点 DAT · 天</span><input v-model.number="params.DAT" :disabled="locked" type="number" min="0" max="365" step="1" placeholder="填写本次施肥时点" /></label><label class="pw-control"><span>水稻类型</span><select aria-label="水稻类型" v-model="params.crop_variety" :disabled="locked"><option value="">请选择</option><option value="general">一般水稻</option><option value="indica">籼稻</option><option value="japonica">粳稻</option></select></label></div></div>
            <details class="pw-model-details" open><summary><span>模型与分级<small>{{ modelSummary }}</small></span><span class="pw-muted">核对 / 收起</span></summary><div class="pw-fields"><label class="pw-control"><span>分级数</span><input v-model.number="params.levels" :disabled="locked" type="number" min="1" max="20" step="1" placeholder="填写分级数量" /></label><label v-if="!isM3m" class="pw-control"><span>PNC 缩放系数</span><input v-model.number="params.pnc_scale" :disabled="locked" type="number" min="0.01" max="1000" placeholder="填写确认后的系数" /></label><div v-if="!isM3m" class="pw-control"><span>当前受控计算选项</span><p>分类：K-means<br/>植被指数：ExG<br/>颜色特征：R/B</p><small>这些选项随输入快照保存；本页暂不开放其他组合。</small></div></div></details>
            <div class="pw-input-group pw-stack"><div class="pw-section-caption"><h3>剂量控制</h3><span>肥料产品用量</span></div><div class="pw-mode" role="radiogroup" aria-label="剂量控制"><button type="button" role="radio" :disabled="locked" :aria-checked="params.dose_control_mode === 'AUTO'" @click="params.dose_control_mode = 'AUTO'">受控自动计算</button><button type="button" role="radio" :disabled="locked" :aria-checked="params.dose_control_mode === 'USER_RANGE'" @click="params.dose_control_mode = 'USER_RANGE'">指定允许范围</button></div><div v-if="params.dose_control_mode === 'USER_RANGE'" class="pw-fields"><label class="pw-control"><span>下限 · kg/亩</span><input v-model.number="params.min_rate_kg_per_mu" type="number" min="0" :disabled="locked" /></label><label class="pw-control"><span>上限 · kg/亩</span><input v-model.number="params.max_rate_kg_per_mu" type="number" min="0" :disabled="locked" /></label></div><p class="pw-muted">结果保持独立，不与其他空间处方平均或合并。</p></div>
          </div><footer class="pw-actions pw-mobile-actions"><button class="pw-secondary" type="button" @click="showSection(1)">返回资产</button><button class="pw-primary" type="button" @click="showSection(3)">下一步 · 核验与提交</button></footer></div>
        </section>
      </div><aside id="spatial-stage-3" class="pw-panel eligibility-rail pw-spatial-pane" :class="{ 'is-active': mobileStep === 3, 'is-ready': qualification?.ready }">
<button class="pw-mobile-section-head" type="button" :aria-expanded="mobileStep === 3" @click="showSection(3)"><b>03</b><span>资格与提交<small>{{ outcome ? outcomeLabel : qualification?.ready ? '输入核验通过' : qualification ? '有条件待修正' : '等待服务端核验' }}</small></span><em>{{ mobileStep === 3 ? '当前' : '展开' }}</em></button>
<div class="pw-section-content"><div class="pw-body pw-stack"><span class="pw-eyebrow">03 / 提交资格</span><h3>{{ checking ? '正在核对输入' : outcome ? outcomeLabel : qualification?.ready ? '输入核验通过' : '尚未满足执行条件' }}</h3><span class="pw-tag" :class="{ 'pw-tag--blocked': !qualification?.ready || outcome?.status === 'outcome_unconfirmed' }">{{ checking ? '检查中' : outcome ? outcomeLabel : qualification?.ready ? '数据就绪' : '暂不能提交' }}</span><p class="pw-muted">{{ outcome ? '原请求输入已保存。请核对该请求的任务状态。' : stale ? '输入已改变，旧资格已失效。请重新检查。' : '资格来自服务端核验，运行环境在提交时核对。' }}</p><div v-if="visibleReasons.length" class="pw-notice"><p v-for="reason in visibleReasons" :key="reason">{{ reason }}</p></div><button v-if="isM3m && qualification?.reason_codes.includes('BAND_MAPPING_AUTHORITY_REQUIRED')" class="pw-secondary pw-mapping-link" type="button" @click="showSection(1, 'mapping-source')">查看波段来源缺项</button><p v-if="error" class="pw-notice" role="alert">{{ error }}</p><label v-if="qualification?.ready && !outcome" class="confirmation"><input v-model="confirmed" type="checkbox" />已核对本次参数与数据来源</label><button v-if="!outcome" type="button" :class="qualification?.ready ? 'pw-secondary' : 'pw-primary'" :disabled="checking || !assetId" @click="check">{{ checking ? '正在核验…' : '检查分析条件' }}</button><button v-if="!outcome" type="button" :class="qualification?.ready ? 'pw-primary' : 'pw-secondary'" :disabled="!qualification?.ready || !confirmed || submitting" @click="submit">{{ submitting ? '正在提交…' : '提交分析' }}</button><p v-if="outcome?.status === 'outcome_unconfirmed'" class="pw-notice">结果尚未确认，输入已锁定。核对原提交将沿用相同请求身份。</p><button v-if="outcome && ['outcome_unconfirmed','accepted','running','cancellation_requested'].includes(outcome.status)" type="button" class="pw-primary" :disabled="submitting" @click="reconcile">{{ outcome?.status === 'outcome_unconfirmed' ? '核对原提交' : '核对任务状态' }}</button><button v-if="outcome?.task_id && outcome.lifecycle.available_actions.includes('request_cancel')" class="pw-danger" type="button" :disabled="submitting" @click="cancel">请求取消任务</button><RouterLink v-if="outcome?.task_id" class="pw-secondary" :to="`/tasks/${encodeURIComponent(outcome.task_id)}`">查看原任务</RouterLink><RouterLink v-if="outcome?.result_id" class="pw-secondary" :to="`/results/${encodeURIComponent(outcome.result_id)}`">打开已有结果</RouterLink><button v-if="outcome && ['success','failed','reused','blocked','cancelled'].includes(outcome.status)" type="button" class="pw-secondary" @click="newExecution">以新身份重新检查</button><small>已受理不表示执行完成。下载产物不表示已下发。</small></div></div></aside></div>
    </template>
  </div>
</template>
<script setup lang="ts">
import SourceAuthorityControl from './SourceAuthorityControl.vue'
import { revealWorkspaceControl } from './workspaceFocus'
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { useWorkspaceStore } from '@/stores/workspace'
import { useAuthStore } from '@/stores/auth'
import type { ExpertToolKey } from '@/domain/expert'
import type { SubmissionEnvelope } from '@/api/agentRouting'
import { qualifySubmission, submitAlgorithm, requestSubmissionCancellation, submissionReason, type SubmissionQualification, type SubmissionOutcome } from '@/api/submissions'
import { assetMatchesExpertModality } from '@/adapters/expert'
import './product-workspace.css'
const props = defineProps<{toolKey:ExpertToolKey}>()
const workspace=useWorkspaceStore(), auth=useAuthStore(), route=useRoute()
const isM3m=computed(()=>props.toolKey==='multispectral')
const blockedTool=computed(()=>['satellite','phenology'].includes(props.toolKey))
const title=computed(()=>({rgb:'RGB 追肥处方',multispectral:'多光谱追肥处方',satellite:'卫星追肥处方',phenology:'生育期预测',cultivation:'栽培方案'})[props.toolKey])
const mode=computed(()=>isM3m.value?'m3m_multiband':'rgb_single')
const sourceRequirements=computed(()=>props.toolKey==='satellite'?['算法所有者确认的稳定源码版本','授权 AOI、日期与场景来源','影像提供者合同与同步结果语义']:['授权天气数据与数据集版本','11 项品种参数集及来源版本','适用地区、品种与确认权限'])
const assets=computed(()=>workspace.assets.filter(a=>assetMatchesExpertModality(a,isM3m.value?'multispectral':'rgb')))
const assetId=ref(''), qualification=ref<SubmissionQualification|null>(null), outcome=ref<SubmissionOutcome|null>(null)
const selected=computed(()=>assets.value.find(a=>a.asset_id===assetId.value))
const initialParameters=()=>({fertilizer_type:'custom',nitrogen_percent:null,Ns:null,DAT:null,levels:null,classification_mode:'kmeans',crop_variety:'',veg_index_mode:'exg',x_mode:'rb',pnc_scale:null,dose_control_mode:'AUTO'})
const params=reactive<Record<string,any>>(initialParameters())
let restoring=false
const checking=ref(false), submitting=ref(false), stale=ref(false), confirmed=ref(false), previewOpen=ref(false), error=ref('')
const locked=computed(()=>submitting.value || Boolean(outcome.value && outcome.value.status!=='blocked'))
const uniqueReasons=computed(()=>[...new Set(qualification.value?.reason_codes.map(submissionReason)||[])])
const outcomeLabel=computed(()=>({accepted:'已受理 · 等待执行',running:'正在执行',success:'执行完成',failed:'执行失败',outcome_unconfirmed:'结果尚未确认',reused:'已复用原结果',cancellation_requested:'取消已请求',cancelled:'已取消',blocked:'提交已阻断'} as Record<string,string>)[outcome.value?.status||'']||'等待核对')
let epoch=0, identity='', freshness: 'REUSE_ALLOWED'|'FRESH_REQUIRED'='REUSE_ALLOWED', pending:SubmissionEnvelope|null=null
function key(){return `rice-spatial-draft-v1:${auth.currentUser?.id}:${auth.currentOrg?.id}:${props.toolKey}`}
function persist(){if(restoring)return;try{localStorage.setItem(key(),JSON.stringify({assetId:assetId.value,params:{...params},pending,outcome:outcome.value}))}catch{}}
function fact(key:string,fallback?:unknown){return String(qualification.value?.assets[0]?.[key] || fallback || '等待服务端核验')}
function envelope():SubmissionEnvelope {
  identity ||= crypto.randomUUID()
  const values={...params}
  if(isM3m.value){delete values.pnc_scale;delete values.veg_index_mode;delete values.x_mode;delete values.classification_mode}
  if(values.dose_control_mode==='AUTO'){delete values.min_rate_kg_per_mu;delete values.max_rate_kg_per_mu}
  return {tool:isM3m.value?'multispectral_fertilization':'rgb_fertilization',mode:mode.value,request_id:identity,idempotency_key:identity,execution_freshness:freshness,assets:assetId.value?[{asset_id:assetId.value,role:'image'}]:[],scope:{},parameters:values,parameter_source_ref:'explicit-user-input',expected_input_fingerprint:qualification.value?.input_fingerprint||undefined}
}
async function check(){const ticket=++epoch;checking.value=true;error.value='';confirmed.value=false;try{const q=await qualifySubmission(envelope());if(ticket!==epoch)return;qualification.value=q;stale.value=false}catch{if(ticket===epoch)error.value='资格核验未完成，请确认连接后重试。'}finally{if(ticket===epoch)checking.value=false}}
async function send(value:SubmissionEnvelope){const ticket=++epoch;submitting.value=true;pending=value;persist();try{const result=await submitAlgorithm(value);if(ticket!==epoch)return;outcome.value=result;error.value=result.reason_codes.map(submissionReason).join('；')}catch{if(ticket===epoch){outcome.value={request_id:value.request_id,status:'outcome_unconfirmed',submitted:false,reason_codes:['RECONCILIATION_REQUIRED'],task_id:null,result_id:null,external_task_id:null,lifecycle:{available_actions:[]}};error.value='提交响应未确认，请核对原请求。'}}finally{if(ticket===epoch){submitting.value=false;persist()}}}
function submit(){if(!qualification.value?.ready||!confirmed.value||submitting.value)return;void send(envelope())}
function reconcile(){if(pending&&!submitting.value)void send(pending)}
async function cancel(){
  if(!outcome.value?.task_id || submitting.value)return
  const ticket=++epoch;submitting.value=true;error.value=''
  try{
    const result=await requestSubmissionCancellation(outcome.value.task_id)
    if(ticket!==epoch)return
    if(result.status==='cancelled')outcome.value={...outcome.value,status:'cancelled',lifecycle:{available_actions:['read_status']}}
    else if(result.raw_response?.cancel_requested===true)outcome.value={...outcome.value,status:'cancellation_requested',lifecycle:{available_actions:['read_status']}}
    else error.value='取消尚未获确认，请核对原任务状态。'
  }catch{if(ticket===epoch)error.value='取消响应未确认，请核对原任务状态。'}
  finally{if(ticket===epoch){submitting.value=false;persist()}}
}
function authorityChanged(){epoch++;checking.value=false;qualification.value=null;confirmed.value=false;stale.value=true;if(!locked.value)identity=''}
function newExecution(){identity='';pending=null;outcome.value=null;qualification.value=null;confirmed.value=false;freshness='FRESH_REQUIRED';stale.value=true;persist()}
watch(()=>JSON.stringify([assetId.value,params]),()=>{epoch++;checking.value=false;stale.value=Boolean(qualification.value)||stale.value;qualification.value=null;confirmed.value=false;identity='';if(!locked.value)outcome.value=null;persist()},{flush:'sync'})
function restoreDraft(){
  epoch++;restoring=true;submitting.value=false;checking.value=false;error.value=''
  pending=null;outcome.value=null;qualification.value=null;confirmed.value=false;identity='';freshness='REUSE_ALLOWED'
  Object.keys(params).forEach(key=>delete params[key]);Object.assign(params,initialParameters());assetId.value=''
  try{
    const saved=JSON.parse(localStorage.getItem(key())||'null')
    if(saved){
      Object.assign(params,saved.params);assetId.value=saved.assetId||'';pending=saved.pending
      outcome.value=saved.outcome || (pending ? {request_id:pending.request_id,status:'outcome_unconfirmed',submitted:false,reason_codes:['RECONCILIATION_REQUIRED'],task_id:null,result_id:null,external_task_id:null,lifecycle:{available_actions:[]}} : null)
      identity=pending?.request_id||'';stale.value=true
    }
    if(typeof route.query.asset==='string'&&!pending)assetId.value=route.query.asset
  }catch{}finally{restoring=false}
}
watch([()=>auth.requestEpoch,()=>props.toolKey],restoreDraft)
onMounted(restoreDraft)
// Presentation-only disclosure; qualification and submit functions above are unchanged.
const mobileStep=ref(1)
const parameterSummary=computed(()=>`N ${params.nitrogen_percent ?? '待填'}% · Ns ${params.Ns ?? '待填'} · ${params.dose_control_mode === 'AUTO' ? '自动剂量' : '指定范围'}`)
const modelSummary=computed(()=>`分级 ${params.levels ?? '待填'}${isM3m.value ? '' : ` · PNC ${params.pnc_scale ?? '待填'} · K-means / ExG / R/B`}`)
const visibleReasons=computed(()=>isM3m.value ? uniqueReasons.value.filter(reason=>reason !== submissionReason('BAND_MAPPING_AUTHORITY_REQUIRED')) : uniqueReasons.value)
function showSection(index:number, target?:string){
  mobileStep.value=index
  requestAnimationFrame(()=>document.getElementById(target || `spatial-stage-${index}`)?.scrollIntoView({block:'start',behavior:'instant'}))
}
watch(outcome,value=>{if(value)mobileStep.value=3})
</script>
<style scoped>
.asset-facts { grid-template-columns:repeat(2,minmax(0,1fr)); }.asset-facts dd { font-size:13px; }.eligibility-rail { align-self:start; position:sticky; top:76px; }.mapping-roles { display:grid; grid-template-columns:repeat(4,1fr); border:1px solid #d6e3e5; border-radius:8px; }.mapping-roles span { padding:13px; border-right:1px solid #d6e3e5; font-weight:600; }.mapping-roles small { display:block; font-weight:400; margin-top:6px; }.confirmation { display:flex; align-items:flex-start; gap:8px; }.confirmation input { margin-top:5px; }
@media(max-width:1100px){.spatial-safe-workspace > .pw-grid { grid-template-columns:minmax(0,1fr); }.eligibility-rail { position:static; }.eligibility-rail .pw-body { display:flex; flex-wrap:wrap; }.eligibility-rail p,.eligibility-rail .pw-notice { flex-basis:100%; }}
@media(max-width:767px){.eligibility-rail { align-self:stretch; width:100%; }.asset-facts { grid-template-columns:1fr; }.mapping-roles { grid-template-columns:repeat(2,1fr); }.spatial-safe-workspace > .pw-grid > .pw-stack { margin-bottom:16px; }.eligibility-rail .pw-body { display:grid; }}
</style>
