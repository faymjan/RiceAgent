<template>
  <div class="phenology-governed" :class="{'has-result':result}">
    <section aria-labelledby="weather-title">
      <h3 id="weather-title">天气来源</h3>
      <p v-if="facts?.mode">{{ facts.mode === 'direct' ? '直播' : '机插' }} · 播种 {{ facts.dates?.sowing_date }}<span v-if="facts.mode === 'transplant'"> · 移栽 {{ facts.dates?.transplanting_date }}</span></p>
      <p v-if="!facts?.weather">尚无适用于当前生产范围的授权天气数据。</p>
      <template v-else>
        <p>{{ facts.weather.coverage_start }} — {{ facts.weather.coverage_end }} · {{ facts.weather.day_count }} 天 · ℃</p>
        <p>仅覆盖当前受控验证范围；按日历日期使用。</p>
        <details><summary>天气来源与版本</summary><dl><dt>来源</dt><dd>{{ facts.weather.source_ref }}</dd><dt>数据集</dt><dd>{{ facts.weather.dataset_id }}</dd><dt>版本</dt><dd>{{ facts.weather.version }}</dd></dl></details>
      </template>
    </section>
    <section aria-labelledby="parameter-set-title">
      <h3 id="parameter-set-title">生育期模型参数集</h3>
      <p class="production-blocked">生产预测仍被阻断 · 参数来源与生产适用性待确认</p>
      <template v-if="facts?.parameter_set">
        <p>待确认/非生产参数 · 仅适用于既有受控验证范围</p>
        <dl class="parameter-identity"><dt>参数集</dt><dd :title="facts.parameter_set.parameter_set_id">{{ facts.parameter_set.parameter_set_id }}</dd><dt>版本</dt><dd :title="facts.parameter_set.version">{{ facts.parameter_set.version }}</dd><dt>来源</dt><dd :title="facts.parameter_set.source_ref">{{ facts.parameter_set.source_ref }}</dd></dl>
        <details><summary>查看 11 项模型参数（只读）</summary><table><caption>包括模型、地理与管理状态量</caption><thead><tr><th>参数</th><th>含义</th><th>值</th></tr></thead><tbody><tr v-for="item in facts.parameter_set.ordered_parameters" :key="item.index"><td>{{ item.name }}</td><td>{{ item.meaning }}</td><td>{{ item.value }}</td></tr></tbody></table></details>
      </template>
      <p v-else>尚无适用于当前范围的模型参数集授权。</p>
    </section>
    <section aria-labelledby="eligibility-title" class="execution-section">
      <h3 id="eligibility-title">核验与执行</h3>
      <p v-if="qualification?.ready" class="controlled-ready">受控验证可执行 · 生产预测不可用</p>
      <ul v-if="qualification && !qualification.ready"><li v-for="reason in reasons" :key="reason">{{ reason }}</li></ul>
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="outcome" role="status">{{ statusLabel }} <span v-if="outcome.task_id">· {{ outcome.task_id }}</span></p>
      <div class="actions">
        <button type="button" :disabled="!completeScope || busy || locked" @click="check">{{ checking ? '核验中…' : '核验预测条件' }}</button>
        <button type="button" :disabled="!qualification?.ready || busy || locked" @click="submit">{{ sending ? '正在提交…' : '运行受控预测' }}</button>
        <button v-if="pending && locked" type="button" :disabled="busy" @click="reconcile">核对原请求</button>
        <button v-if="outcome?.task_id" type="button" :disabled="busy" @click="readTask">刷新任务</button>
        <button v-if="canCancel" type="button" :disabled="busy" @click="cancel">请求取消</button>
        <button v-if="terminal" type="button" :disabled="busy" @click="fresh">重新预测</button>
      </div>
    </section>
    <section aria-labelledby="prediction-title" class="prediction-result">
      <h3 id="prediction-title">预测结果</h3>
      <p v-if="!result">完成预测后，在这里查看各阶段日期与模型提示。</p>
      <template v-else>
        <p>受控模型预测 · 不可直接用于生产决策</p>
        <ol class="prediction-timeline" aria-label="10 个生育期预测阶段"><li v-for="stage in stages" :key="stage.key"><span>{{ stage.label }}</span><time v-if="stage.date">{{ stage.date }}</time><span v-else>{{ stage.key === 'transplanting' && facts?.mode === 'direct' ? '直播不适用' : '未返回日期' }}</span></li></ol>
        <details><summary>阶段日期表</summary><table><thead><tr><th>阶段</th><th>预测日期</th></tr></thead><tbody><tr v-for="stage in stages" :key="stage.key"><td>{{ stage.label }}</td><td>{{ stage.date || '无日期' }}</td></tr></tbody></table></details>
        <aside v-if="result.warnings.length"><h4>预测提示</h4><ul><li v-for="warning in result.warnings" :key="warning">{{ warning }}</li></ul></aside>
        <p>成果 {{ result.result_id }} · 模型版本 {{ result.algorithm_version }}</p>
        <RouterLink v-if="result.result_id" :to="`/results/${result.result_id}`">打开已有成果</RouterLink>
        <button type="button" :disabled="busy" @click="readExact">读取此成果</button>
        <details><summary>原始结果与来源记录</summary><pre>{{ JSON.stringify({raw: result.raw_response, source: result.runtime_source_identity, inputs: result.input_snapshot}, null, 2) }}</pre></details>
      </template>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import { get } from '@/api/client'
import { qualifySubmission, submitAlgorithm, requestSubmissionCancellation, submissionReason, type SubmissionQualification, type SubmissionOutcome } from '@/api/submissions'
import type { SubmissionEnvelope } from '@/api/agentRouting'
import { useAuthStore } from '@/stores/auth'

const props = defineProps<{farmId: string; fieldId: string; seasonId: string}>()
const auth = useAuthStore()
const emit = defineEmits<{(event:'qualified'):void}>()
type Prediction = {task_id: string; result_id: string; status: string; algorithm_version: string; summary: {phenology_dates?: Record<string, string | null>}; warnings: string[]; raw_response: unknown; runtime_source_identity: unknown; input_snapshot: unknown}
const qualification = ref<SubmissionQualification | null>(null)
const outcome = ref<SubmissionOutcome | null>(null)
const result = ref<Prediction | null>(null)
const pending = ref<SubmissionEnvelope | null>(null)
const checking = ref(false), sending = ref(false), error = ref('')
let identity = '', epoch = 0, timer: ReturnType<typeof setTimeout> | undefined
let freshness: 'REUSE_ALLOWED' | 'FRESH_REQUIRED' = 'REUSE_ALLOWED'
const facts = computed(() => qualification.value?.phenology)
const completeScope = computed(() => Boolean(props.farmId && props.fieldId && props.seasonId))
const busy = computed(() => checking.value || sending.value)
const terminal = computed(() => Boolean(outcome.value && ['success','reused','failed','cancelled'].includes(outcome.value.status)))
const locked = computed(() => Boolean(pending.value && !terminal.value))
const canCancel = computed(() => outcome.value?.lifecycle.available_actions.includes('request_cancel') && !terminal.value)
const reasons = computed(() => [...new Set(qualification.value?.reason_codes.map(submissionReason) || [])])
const statusLabel = computed(() => ({accepted:'预测任务已受理', running:'正在计算预测日期', success:'预测完成', reused:'已读取已有成果', failed:'预测失败', cancelled:'任务已取消', cancellation_requested:'取消请求已发送', outcome_unconfirmed:'提交状态待核对', blocked:'当前条件不满足'})[outcome.value?.status || ''] || '正在核对任务')
const labels: Record<string,string> = {sowing:'播种', emergence:'出苗', transplanting:'移栽', tillering:'分蘖', jointing:'拔节', booting:'孕穗', heading:'抽穗', flowering:'开花', filling:'灌浆', maturity:'成熟'}
const stages = computed(() => Object.entries(labels).map(([key,label]) => ({key,label,date:result.value?.summary.phenology_dates?.[key]})))
const storageKey = computed(() => `phenology-request:${auth.currentOrg?.id}:${auth.currentUser?.id}:${props.farmId}:${props.fieldId}:${props.seasonId}`)
function persist() { if (pending.value) sessionStorage.setItem(storageKey.value, JSON.stringify(pending.value)) }
function envelope(): SubmissionEnvelope {
  identity ||= crypto.randomUUID()
  return {tool:'phenology', mode:'phenology_async', request_id:identity, idempotency_key:identity,
    execution_freshness:freshness, assets:[], parameters:{}, scope:{farm_id:props.farmId, season_id:props.seasonId, fields:[{field_id:props.fieldId}]},
    parameter_source_ref:facts.value?.parameter_set?.version, expected_input_fingerprint:qualification.value?.input_fingerprint || undefined}
}
async function check() {
  const ticket = ++epoch; checking.value = true; error.value = ''
  try { const value = await qualifySubmission(envelope()); if(ticket === epoch) {qualification.value = value; emit('qualified')} }
  catch { if(ticket === epoch) error.value = '核验未完成，请稍后重试。' }
  finally { if(ticket === epoch) checking.value = false }
}
async function send(value: SubmissionEnvelope) {
  const ticket = epoch; sending.value = true; pending.value = value; persist(); error.value = ''
  try {
    const response = await submitAlgorithm(value)
    if(ticket !== epoch) return
    outcome.value = response
    if(response.status === 'blocked') { error.value = response.reason_codes.map(submissionReason).join('；'); pending.value = null; sessionStorage.removeItem(storageKey.value) }
    if(response.task_id) await readTask()
  } catch { if(ticket === epoch) error.value = '提交响应未确认，请核对原请求，勿重复创建。' }
  finally { if(ticket === epoch) sending.value = false }
}
function submit() { if(qualification.value?.ready && !locked.value && !busy.value) void send(envelope()) }
function reconcile() { if(pending.value) void send(pending.value) }
async function readTask() {
  const taskId = outcome.value?.task_id; if(!taskId) return
  const ticket = epoch
  try {
    const value = await get<Prediction>(`/api/algorithms/tasks/${encodeURIComponent(taskId)}/envelope`)
    if(ticket !== epoch) return
    outcome.value = {...outcome.value!, status:value.status, result_id:value.result_id}
    if(value.status === 'success') { result.value = value; await readExact() }
    else if(['queued','running','waiting_for_algorithm'].includes(value.status)) { clearTimeout(timer); timer = setTimeout(() => void readTask(), 1500) }
  } catch { if(ticket === epoch) error.value = '任务状态暂不可读，请刷新原任务。' }
}
async function readExact() {
  if(!outcome.value?.task_id) return
  const ticket = epoch
  try { await get(`/api/algorithms/tasks/${encodeURIComponent(outcome.value.task_id)}/result`); if(ticket === epoch) error.value = '' }
  catch { if(ticket === epoch) error.value = '已有成果暂不可读取。' }
}
async function cancel() {
  if(!outcome.value?.task_id) return
  const ticket = epoch
  try { const value = await requestSubmissionCancellation(outcome.value.task_id); if(ticket === epoch) { outcome.value = {...outcome.value!, status:value.status === 'cancelled' ? 'cancelled' : 'cancellation_requested'}; await readTask() } }
  catch { if(ticket === epoch) error.value = '取消状态未确认，请刷新原任务。' }
}
function fresh() { sessionStorage.removeItem(storageKey.value); identity=''; pending.value=null; outcome.value=null; result.value=null; qualification.value=null; freshness='FRESH_REQUIRED'; void check() }
watch(storageKey, () => {
  epoch++; clearTimeout(timer); qualification.value=null; outcome.value=null; result.value=null; pending.value=null; identity=''; error.value=''; checking.value=false; sending.value=false; freshness='REUSE_ALLOWED'
  try { const saved=sessionStorage.getItem(storageKey.value); if(saved) { pending.value=JSON.parse(saved); error.value='存在已提交请求，请核对原请求后继续。' } } catch { error.value='本地请求记录不可读，请从任务中心核对已有任务。' }
}, {immediate:true})
onUnmounted(() => {epoch++; clearTimeout(timer)})
</script>

<style scoped>
.phenology-governed { display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:var(--v2-space-4); padding:var(--v2-space-5); min-width:0; }
section { border-top:var(--v2-divider); padding-block:var(--v2-space-3); min-width:0; }
.execution-section,.prediction-result { grid-column:1 / -1; }
.has-result .prediction-result { grid-row:1; background:var(--v2-professional-surface-subtle); border-radius:var(--v2-radius-control); padding:var(--v2-space-4); }
h3 { font:var(--v2-type-section-title); margin:0 0 var(--v2-space-3); }
p, dd, li { overflow-wrap:anywhere; }
p { color:var(--v2-color-text-secondary); margin:var(--v2-space-2) 0; font-size:13px; line-height:1.6; }
.parameter-identity dd { overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
.production-blocked { border-left:3px solid var(--v2-professional-identity); padding-left:var(--v2-space-3); }
.controlled-ready { color:var(--v2-professional-ready-strong); font-weight:700; }
dl { display:grid; grid-template-columns:5em minmax(0,1fr); gap:var(--v2-space-2); font-size:12px; } dd { margin:0; }
details { margin-block:var(--v2-space-3); } summary { cursor:pointer; padding-block:var(--v2-space-2); }
table { border-collapse:collapse; width:100%; font-size:12px; } td,th { text-align:left; border-bottom:var(--v2-divider); padding:var(--v2-space-2); overflow-wrap:anywhere; }
.actions { display:flex; flex-wrap:wrap; gap:var(--v2-space-3); }
button { min-height:44px; border:1px solid var(--v2-professional-divider); background:var(--v2-professional-surface); color:var(--v2-professional-heading); border-radius:var(--v2-radius-control); padding:var(--v2-space-2) var(--v2-space-4); cursor:pointer; }
button:disabled { opacity:.5; cursor:default; }
.prediction-timeline { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:var(--v2-space-4); padding:0; list-style:none; }
.prediction-timeline li { border-top:3px solid var(--v2-professional-identity); padding-top:var(--v2-space-3); display:grid; gap:var(--v2-space-2); }
.prediction-timeline time { font-weight:700; }
.prediction-result aside { border-top:var(--v2-divider); margin-top:var(--v2-space-4); padding-top:var(--v2-space-3); font-size:12px; line-height:1.7; }
.prediction-result h4 { margin:0; }.prediction-result ul { margin:var(--v2-space-2) 0; padding-left:var(--v2-space-4); }
.prediction-result a { color:var(--v2-professional-identity); margin-right:var(--v2-space-3); }
pre { white-space:pre-wrap; overflow-wrap:anywhere; font-size:11px; max-height:24rem; overflow:auto; }
@media(max-width:768px) { .phenology-governed {grid-template-columns:minmax(0,1fr)} .prediction-timeline { grid-template-columns:repeat(2,minmax(0,1fr)); } }
@media(max-width:520px) { .phenology-governed {padding:var(--v2-space-3)} .prediction-timeline { grid-template-columns:minmax(0,1fr); gap:0; } .prediction-timeline li { border-top:0; border-left:3px solid var(--v2-professional-identity); padding:var(--v2-space-3) var(--v2-space-4); } .actions button { flex:1 1 100%; } table { table-layout:fixed; } }
</style>
